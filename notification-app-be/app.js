const express = require("express");
const app = express();

const Log = require("../logging-middleware");
const notificationRoutes = require("./routes/notificationRoutes");

app.use(express.json());

app.use("/notifications", notificationRoutes);

app.listen(3000, async () => {

    await Log(
        "backend",
        "info",
        "service",
        "Notification service started on port 3000"
    );

    console.log("Notification Server Running on Port 3000");
});