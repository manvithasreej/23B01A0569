const express = require("express");
const app = express();

const vehicleRoutes = require("./routes/vehicleRoutes");

app.use(express.json());

app.use("/schedule", vehicleRoutes);

app.listen(4000, () => {
    console.log("Vehicle Scheduler Running");
});