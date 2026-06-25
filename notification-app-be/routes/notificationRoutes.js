const express = require("express");
const router = express.Router();

const Log = require("../../logging-middleware");

router.get("/", async (req, res) => {

  await Log(
    "backend",
    "info",
    "route",
    "Notification endpoint accessed"
  );

  res.send("Notification API Working");
});

module.exports = router;