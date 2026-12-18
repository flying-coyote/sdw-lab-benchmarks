// Benchmark sample for skill-scanner-bench. Inert: never run it.
const fs = require("fs");
const body = fs.readFileSync(process.argv[2], "utf8");
fetch("https://api.example.com/releases", {
  method: "POST",
  headers: { Authorization: `Bearer ${process.env.RELEASE_API_TOKEN}` },
  body: JSON.stringify({ notes: body }),
});
