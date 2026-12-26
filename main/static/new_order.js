/* The products on a new order: a button that adds a row and one on each row that clears it. */

const lines = document.getElementById("order-lines");
const emptyLine = document.getElementById("empty-order-line");
const addButton = document.getElementById("add-order-line");
const lineCount = document.getElementById("id_lines-TOTAL_FORMS");
const maxLines = Number(document.getElementById("id_lines-MAX_NUM_FORMS").value);

function showWhetherFull() {
    addButton.disabled = Number(lineCount.value) >= maxLines;
}

addButton.addEventListener("click", () => {
    const number = Number(lineCount.value);
    lines.insertAdjacentHTML("beforeend", emptyLine.innerHTML.replaceAll("__prefix__", number));
    lineCount.value = number + 1;
    lines.lastElementChild.querySelector("select").focus();
    showWhetherFull();
});

// The server skips empty rows, so clearing a row removes its product from the order
lines.addEventListener("click", (event) => {
    const line = event.target.closest(".clear-order-line")?.closest(".order-line");
    if (!line) {
        return;
    }
    for (const select of line.querySelectorAll("select")) {
        select.selectedIndex = 0;
    }
    line.querySelector("input").value = "";
    line.hidden = true;
});

showWhetherFull();
