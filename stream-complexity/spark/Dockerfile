# P arm (STREAM-COMPLEXITY v4): official Apache Spark 4.3.0 image (index digest pinned per the
# pre-reg Versions table) plus the Kafka source/sink jars, fetched from Maven Central at build time
# the way streaming/Dockerfile.flink bakes S's connector. Jars = spark-sql-kafka-0-10 and its
# non-provided compile deps that the base image lacks (token provider, kafka-clients, commons-pool2).
FROM apache/spark:4.3.0-scala2.13-java21-python3-ubuntu@sha256:3dedc5c8665a6f472e2f0a3a828207a79a30785090ef325d3af219cb90a73d63
USER root
RUN M=https://repo1.maven.org/maven2 && cd /opt/spark/jars && \
    for j in org/apache/spark/spark-sql-kafka-0-10_2.13/4.3.0/spark-sql-kafka-0-10_2.13-4.3.0 \
             org/apache/spark/spark-token-provider-kafka-0-10_2.13/4.3.0/spark-token-provider-kafka-0-10_2.13-4.3.0 \
             org/apache/kafka/kafka-clients/3.9.2/kafka-clients-3.9.2 \
             org/apache/commons/commons-pool2/2.13.1/commons-pool2-2.13.1; do curl -fSLO $M/$j.jar; done
RUN mkdir /checkpoints && chown spark /checkpoints
USER spark
