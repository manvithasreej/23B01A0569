require('dotenv').config();
const axios = require("axios");

const TOKEN = process.env.TOKEN;

const headers = {
    authorization: `Bearer ${TOKEN}`
};

async function getDepots() {
    const response = await axios.get(
        "http://4.224.186.213/evaluation-service/depots",
        { headers }
    );

    return response.data.depots;
}

async function getVehicles() {
    const response = await axios.get(
        "http://4.224.186.213/evaluation-service/vehicles",
        { headers }
    );

    return response.data.vehicles;
}

function knapsack(tasks, capacity) {

    const n = tasks.length;

    const dp = Array(n + 1)
        .fill()
        .map(() => Array(capacity + 1).fill(0));

    for (let i = 1; i <= n; i++) {

        const duration = tasks[i - 1].Duration;
        const impact = tasks[i - 1].Impact;

        for (let w = 0; w <= capacity; w++) {

            if (duration <= w) {
                dp[i][w] = Math.max(
                    impact + dp[i - 1][w - duration],
                    dp[i - 1][w]
                );
            } else {
                dp[i][w] = dp[i - 1][w];
            }
        }
    }

    return dp[n][capacity];
}

module.exports = {
    getDepots,
    getVehicles,
    knapsack
};