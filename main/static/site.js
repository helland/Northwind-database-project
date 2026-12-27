/* Runs on every page: the tables, the forms, the print button and fields to copy from. */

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

// Screen readers list the pagers by name, so on a page with two tables each needs its own
for (const [index, pager] of document.querySelectorAll(".dt-paging nav").entries()) {
    pager.setAttribute("aria-label", `Pages of table ${index + 1}`);
}

for (const form of document.querySelectorAll("form[data-confirm]")) {
    form.addEventListener("submit", (event) => {
        if (!window.confirm(form.dataset.confirm)) {
            event.preventDefault();
        }
    });
}

// Someone who clicks twice should not place two orders. A page that the browser kept and shows again
// with the back button can be sent again.
const sentForms = new Set();
for (const form of document.querySelectorAll("form[method=post]")) {
    form.addEventListener("submit", (event) => {
        if (sentForms.has(form)) {
            event.preventDefault();
        } else if (!event.defaultPrevented) {
            sentForms.add(form);
        }
    });
}
window.addEventListener("pageshow", () => sentForms.clear());

for (const field of document.querySelectorAll("input[readonly]")) {
    field.addEventListener("focus", () => field.select());
}

for (const button of document.querySelectorAll("[data-print]")) {
    button.addEventListener("click", () => window.print());
}
