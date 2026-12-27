/* Draws the charts. The figures of each one are in a JSON block next to its canvas. */

// The chosen period, and the year before in a quieter colour
const SERIES_COLOURS = ["#257de0", "#8a939b"];
const FILL_COLOUR = "#257de01a";
const GRID_COLOUR = "#e7e7e7";
const TEXT_COLOUR = "#666666";

const BAR_RADIUS_PX = 4;
const BAR_SHARE_OF_ROW = 0.75;
const BAR_SHARE_OF_PAIR = 0.9;
const LINE_WIDTH_PX = 2;
const MARKER_RADIUS_PX = 4;
const MOST_TICKS = 6;
const GAP_BETWEEN_DATES_PX = 16;
const LEGEND_BOX_PX = 12;

// Long names leave no room for the bars on a phone
const NARROW_CHART_PX = 500;
const LONGEST_NAME = 18;

const FORMATS = {
    money: {
        value: new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" }),
        axis: new Intl.NumberFormat("en-US", {
            style: "currency",
            currency: "USD",
            notation: "compact",
            maximumFractionDigits: 2,
            trailingZeroDisplay: "stripIfInteger",
        }),
    },
    days: {
        value: new Intl.NumberFormat("en-US", { maximumFractionDigits: 1 }),
        axis: new Intl.NumberFormat("en-US", { maximumFractionDigits: 1 }),
    },
    units: {
        value: new Intl.NumberFormat("en-US"),
        axis: new Intl.NumberFormat("en-US"),
    },
};

/* A vertical line through the date the pointer is at. */
const crosshair = {
    id: "crosshair",
    beforeDatasetsDraw(chart) {
        const [active] = chart.getActiveElements();
        if (!active) {
            return;
        }
        const { ctx, chartArea } = chart;
        ctx.save();
        ctx.strokeStyle = TEXT_COLOUR;
        ctx.beginPath();
        ctx.moveTo(active.element.x, chartArea.top);
        ctx.lineTo(active.element.x, chartArea.bottom);
        ctx.stroke();
        ctx.restore();
    },
};

function shorten(name, chart) {
    if (chart.width >= NARROW_CHART_PX || name.length <= LONGEST_NAME) {
        return name;
    }
    return `${name.slice(0, LONGEST_NAME - 1).trimEnd()}…`;
}

function lineStyle(values, index) {
    // Without a neighbour there is no line, so the point itself has to show
    const isAlone = (point) => values[point - 1] == null && values[point + 1] == null;
    return {
        borderColor: SERIES_COLOURS[index],
        backgroundColor: FILL_COLOUR,
        fill: index === 0,
        borderWidth: LINE_WIDTH_PX,
        pointBackgroundColor: SERIES_COLOURS[index],
        pointRadius: (context) => (isAlone(context.dataIndex) ? MARKER_RADIUS_PX : 0),
        pointHoverRadius: MARKER_RADIUS_PX,
    };
}

function barStyle(index) {
    return {
        backgroundColor: SERIES_COLOURS[index],
        borderRadius: BAR_RADIUS_PX,
        categoryPercentage: BAR_SHARE_OF_ROW,
        barPercentage: BAR_SHARE_OF_PAIR,
    };
}

function draw(canvas, figures) {
    const format = FORMATS[figures.unit];
    const nameAxis = {
        border: { display: false },
        grid: { display: false },
        ticks: {
            color: TEXT_COLOUR,
            autoSkip: figures.isLine,
            autoSkipPadding: GAP_BETWEEN_DATES_PX,
            maxRotation: 0,
            callback(value) {
                return shorten(this.getLabelForValue(value), this.chart);
            },
        },
    };
    const valueAxis = {
        beginAtZero: true,
        border: { display: false },
        grid: { color: GRID_COLOUR },
        ticks: {
            color: TEXT_COLOUR,
            maxTicksLimit: MOST_TICKS,
            callback: (value) => format.axis.format(value),
        },
    };
    new Chart(canvas, {
        type: figures.isLine ? "line" : "bar",
        data: {
            labels: figures.names,
            datasets: figures.series.map((series, index) => ({
                label: series.name,
                data: series.values,
                ...(figures.isLine ? lineStyle(series.values, index) : barStyle(index)),
            })),
        },
        options: {
            indexAxis: figures.isLine ? "x" : "y",
            animation: false,
            maintainAspectRatio: false,
            interaction: { mode: "index", axis: figures.isLine ? "x" : "y", intersect: false },
            scales: figures.isLine
                ? { x: nameAxis, y: valueAxis }
                : { x: valueAxis, y: nameAxis },
            plugins: {
                legend: {
                    display: figures.series.length > 1,
                    align: "end",
                    labels: {
                        color: TEXT_COLOUR,
                        boxWidth: LEGEND_BOX_PX,
                        boxHeight: LEGEND_BOX_PX,
                    },
                },
                tooltip: {
                    callbacks: {
                        label: ({ dataset, raw }) => `${dataset.label}: ${format.value.format(raw)}`,
                    },
                },
            },
        },
        plugins: figures.isLine ? [crosshair] : [],
    });
}

Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;

for (const chart of document.querySelectorAll(".chart")) {
    const figures = chart.querySelector("script[type='application/json']");
    draw(chart.querySelector("canvas"), JSON.parse(figures.textContent));
}
