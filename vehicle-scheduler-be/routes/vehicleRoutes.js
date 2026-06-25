const express = require("express");
const router = express.Router();

const Log = require("../../logging-middleware");

const {
    getDepots,
    getVehicles,
    knapsack
} = require("../services/schedulerService");

router.get("/", async (req, res) => {

    try {

        await Log(
            "backend",
            "info",
            "route",
            "Vehicle scheduler request received"
        );

        const depots = await getDepots();
        const vehicles = await getVehicles();

        const result = depots.map(depot => ({
            depotId: depot.ID,
            mechanicHours: depot.MechanicHours,
            maxImpact: knapsack(
                vehicles,
                depot.MechanicHours
            )
        }));

        await Log(
            "backend",
            "info",
            "service",
            "Vehicle scheduling completed"
        );

        res.json(result);

    } catch (error) {

        await Log(
            "backend",
            "error",
            "handler",
            error.message
        );

        res.status(500).json({
            error: error.message
        });
    }
});

module.exports = router;