/* Runs on every page: the tables, a question before some forms are sent, and the print button. */

const ROWS_PER_PAGE = 25;

// The templates decide which columns stand on the right. DataTables would move every date and id.
for (const type of DataTable.types()) {
    DataTable.type(type, "className", "");
}

new DataTable("table.datatable", {
    pageLength: ROWS_PER_PAGE,
    responsive: true,
    order: [],
    language: { search: "Filter:" },
    columnDefs: [{ targets: "nowrap", className: "text-nowrap" }],
});

for (const form of document.querySelectorAll("form[data-confirm]")) {
    form.addEventListener("submit", (event) => {
        if (!window.confirm(form.dataset.confirm)) {
            event.preventDefault();
        }
    });
}

for (const button of document.querySelectorAll("[data-print]")) {
    button.addEventListener("click", () => window.print());
}
