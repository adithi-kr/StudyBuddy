// Draws the three charts on the Performance page.
(function () {
    if (!window.Chart) return; // offline: the tables still work

    const data = JSON.parse(document.getElementById("chartData").textContent);
    const STUDIED = "#5b49a8";
    const COMPARE = "#e0679f";

    Chart.defaults.color = "#4a3f6b";
    Chart.defaults.font.family = "Nunito, sans-serif";
    Chart.defaults.font.size = 13;
    Chart.defaults.maintainAspectRatio = false;
    Chart.defaults.animation = false;

    const readable = hours => {
        const minutes = Math.round(hours * 60);
        return (minutes >= 60 ? Math.floor(minutes / 60) + "h " : "") + (minutes % 60) + "m";
    };
    const shortDate = iso => new Date(iso + "T00:00").toLocaleDateString(undefined, { day: "numeric", month: "short" });

    function options(series, horizontal) {
        const values = { beginAtZero: true, grid: { color: "#ece8f7" }, border: { display: false }, ticks: { callback: v => v + "h", maxTicksLimit: 6 } };
        const names = { grid: { display: false } };
        return {
            indexAxis: horizontal ? "y" : "x",
            interaction: { mode: "index", axis: horizontal ? "y" : "x", intersect: false },
            scales: horizontal ? { x: values, y: names } : { x: names, y: values },
            plugins: {
                legend: { display: series > 1, align: "start", labels: { usePointStyle: true, boxHeight: 8 } },
                tooltip: { callbacks: { label: c => c.dataset.label + ": " + readable(c.raw || 0) } },
            },
        };
    }

    const bars = (label, values, color) => ({
        label, data: values, backgroundColor: color, borderRadius: 4, maxBarThickness: 24,
        borderColor: "#fff", borderWidth: { left: 1, right: 1 },
    });

    const week = [bars("Studied", data.week.studied, STUDIED)];
    if (data.week.planned) week.unshift(bars("Planned", data.week.planned, COMPARE));
    new Chart(document.getElementById("week"), {
        type: "bar",
        data: { labels: data.week.labels, datasets: week },
        options: options(week.length),
    });

    const subjects = document.getElementById("subjects");
    if (subjects) {
        new Chart(subjects, {
            type: "bar",
            data: {
                labels: data.subjects.names.slice(0, 8).map(n => n.length > 18 ? n.slice(0, 17) + "…" : n),
                datasets: [bars("Studied", data.subjects.hours.slice(0, 8), STUDIED)],
            },
            options: options(1, true),
        });
    }

    const line = (label, values, color) => ({
        label, data: values, borderColor: color, backgroundColor: color,
        borderWidth: 2, pointRadius: 4, pointBorderColor: "#fff", pointBorderWidth: 2, pointHoverRadius: 6,
    });
    new Chart(document.getElementById("weeks"), {
        type: "line",
        data: {
            labels: data.weeks.starts.map(shortDate),
            datasets: [
                line("Hours", data.weeks.hours, STUDIED),
                { ...line("4-week average", data.weeks.average, COMPARE), pointRadius: 0, borderDash: [6, 4] },
            ],
        },
        options: options(2),
    });
})();
