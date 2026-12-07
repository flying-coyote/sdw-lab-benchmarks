"""P arm detection: >=5 failed logins per (user, src_ip) per 60 s epoch-aligned event-time window,
Spark 4.3.0 Real-Time Mode (pre-reg Detection bullet). Resubmitted by the container entrypoint on
every start, so a restart restores state and Kafka offsets from the checkpoint with no operator step."""
from pyspark.sql import SparkSession
from pyspark.sql import functions as F

spark = (SparkSession.builder.appName("smx-rtm-detect")
         .config("spark.sql.shuffle.partitions", "2")
         .config("spark.sql.adaptive.enabled", "false")
         .config("spark.sql.session.timeZone", "UTC").getOrCreate())
events = (spark.readStream.format("kafka").option("kafka.bootstrap.servers", "smx-kafka:9092")
          .option("subscribe", "smx-auth").option("startingOffsets", "earliest").load()
          .select(F.from_json(F.col("value").cast("string"),
                              "user STRING, src_ip STRING, status STRING, time LONG, ingest_wall_ts DOUBLE").alias("e"))
          .select("e.*").filter(F.col("status") == "failure")
          .withColumn("event_time", F.col("time").cast("timestamp")))
alerts = (events.withWatermark("event_time", "2 seconds")
          .groupBy(F.window("event_time", "60 seconds").alias("w"), "user", "src_ip")
          .agg(F.count("*").alias("failure_count"), F.max("ingest_wall_ts").alias("last_ingest_wall_ts"))
          .filter(F.col("failure_count") >= 5)
          .select(F.to_json(F.struct("user", "src_ip", F.col("w.start").cast("long").alias("window_start"),
                                     F.col("w.end").cast("long").alias("window_end"),
                                     "failure_count", "last_ingest_wall_ts")).alias("value")))
(alerts.writeStream.format("kafka").option("kafka.bootstrap.servers", "smx-kafka:9092")
 .option("topic", "smx-alerts-spark").option("checkpointLocation", "/checkpoints/rtm")
 .outputMode("update")
 .trigger(realTime="10 seconds")
 .start().awaitTermination())
