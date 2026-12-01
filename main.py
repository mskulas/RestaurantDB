"""Application entry point and main-window composition."""

import sqlite3
import tkinter
import tkinter.ttk
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List
from tkinter import messagebox

from database import LOW_STOCK_THRESHOLDS, TABLE_QUERIES, connect_database
from dialogs import (
    open_ingredient_suppliers,
    open_inventory_order_form,
    open_order_form,
)
from operations import calculate_menu_item_cost


def main() -> None:
    """Build the restaurant dashboard and start Tkinter's event loop."""
    connection, cursor = connect_database()
    cursor.execute("SELECT id, location, budget FROM Restaurants ORDER BY location")
    locations = cursor.fetchall()

    root = tkinter.Tk()
    root.title("Restaurant Management System")
    root.geometry("800x600")
    root.configure(bg="#f0f0f0")

    tkinter.Label(
        root,
        text="Restaurant Inventory Management System",
        font=("Helvetica", 24, "bold"),
        bg="#f0f0f0",
    ).pack(pady=20)

    # Keep restaurant IDs separate from the names shown in the location menu.
    location_options: Dict[str, int] = {
        name: location_id for location_id, name, _budget in locations
    }
    location_budgets: Dict[str, Any] = {
        name: budget for _location_id, name, budget in locations
    }
    location_var = tkinter.StringVar(value="Select a Location")
    tkinter.OptionMenu(
        root,
        location_var,
        *location_options.keys(),
    ).pack(pady=10)

    budget_var = tkinter.StringVar(value="Budget: Select a location")
    tkinter.ttk.Label(
        root,
        textvariable=budget_var,
        font=("Helvetica", 12, "bold"),
    ).pack(pady=(0, 8))

    tab_control = tkinter.ttk.Notebook(root)
    tab_control.pack(fill="both", expand=True, padx=10, pady=10)
    tabs = ["Inventory", "Staff", "Suppliers", "Menu", "Order History"]
    tables: Dict[str, tkinter.ttk.Treeview] = {}
    menu_summary_vars: Dict[str, tkinter.StringVar] = {}
    location_required_buttons: List[tkinter.ttk.Button] = []
    selection_buttons: Dict[str, tkinter.ttk.Button] = {}

    # Build tabs and keep references to buttons whose state depends on selection.
    for tab in tabs:
        tab_frame = tkinter.Frame(tab_control, bg="#f0f0f0")
        tab_control.add(tab_frame, text=tab)
        if tab == "Inventory":
            button_frame = tkinter.ttk.Frame(tab_frame)
            button_frame.pack(anchor="w", padx=10, pady=5)

            order_ingredients_button = tkinter.ttk.Button(
                button_frame,
                text="Order Ingredients",
                command=lambda: open_inventory_order_form(
                    root,
                    cursor,
                    connection,
                    location_var,
                    location_options,
                    location_budgets,
                    update_tables,
                ),
                state="disabled",
            )
            order_ingredients_button.pack(side="left")
            location_required_buttons.append(order_ingredients_button)

            selection_buttons["inventory_suppliers"] = tkinter.ttk.Button(
                button_frame,
                text="See Suppliers",
                command=lambda: open_ingredient_suppliers(
                    root,
                    cursor,
                    connection,
                    location_var,
                    location_options,
                    tables["Inventory"],
                    update_tables,
                ),
                state="disabled",
            )
            selection_buttons["inventory_suppliers"].pack(
                side="left",
                padx=(8, 0),
            )

        if tab == "Menu":
            summary_frame = tkinter.ttk.LabelFrame(
                tab_frame,
                text="Per-Sale Summary (ingredient cost only)",
            )
            summary_frame.pack(side="bottom", fill="x", padx=10, pady=8)
            summary_items = (
                ("Ingredient Cost", "ingredient_cost"),
                ("Menu Price", "menu_price"),
                ("Profit per Sale", "profit"),
            )
            for column, (label, key) in enumerate(summary_items):
                tkinter.ttk.Label(summary_frame, text=label).grid(
                    row=0,
                    column=column,
                    padx=12,
                    pady=(6, 2),
                )
                menu_summary_vars[key] = tkinter.StringVar(
                    value="Select a menu item"
                )
                tkinter.ttk.Label(
                    summary_frame,
                    textvariable=menu_summary_vars[key],
                ).grid(row=1, column=column, padx=12, pady=(2, 6))

        if tab == "Order History":
            add_order_button = tkinter.ttk.Button(
                tab_frame,
                text="Add Order",
                command=lambda: open_order_form(
                    root,
                    cursor,
                    connection,
                    location_var,
                    location_options,
                    location_budgets,
                    update_tables,
                ),
                state="disabled",
            )
            add_order_button.pack(anchor="w", padx=10, pady=5)
            location_required_buttons.append(add_order_button)

        table = tkinter.ttk.Treeview(tab_frame)
        table.pack(fill="both", expand=True)
        tables[tab] = table

    def update_menu_summary(_event: Any = None) -> None:
        selected_items = tables["Menu"].selection()
        restaurant_id = location_options.get(location_var.get())
        if not selected_items or restaurant_id is None:
            for variable in menu_summary_vars.values():
                variable.set("Select a menu item")
            return

        menu_item_id = int(
            tables["Menu"].item(selected_items[0], "values")[0]
        )
        try:
            ingredient_cost, menu_price = calculate_menu_item_cost(
                cursor,
                menu_item_id,
                restaurant_id,
            )
        except (ValueError, sqlite3.Error) as error:
            for variable in menu_summary_vars.values():
                variable.set("Unavailable")
            messagebox.showerror(
                "Could Not Calculate Menu Cost",
                str(error),
                parent=root,
            )
            return

        profit = (menu_price - ingredient_cost).quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP,
        )
        menu_summary_vars["ingredient_cost"].set(f"${ingredient_cost:,.2f}")
        menu_summary_vars["menu_price"].set(f"${menu_price:,.2f}")
        menu_summary_vars["profit"].set(f"${profit:,.2f}")

    def update_location_buttons() -> None:
        state = (
            "normal"
            if location_options.get(location_var.get()) is not None
            else "disabled"
        )
        for button in location_required_buttons:
            button.configure(state=state)

    def update_inventory_supplier_button(_event: Any = None) -> None:
        has_location = location_options.get(location_var.get()) is not None
        has_one_selection = len(tables["Inventory"].selection()) == 1
        state = "normal" if has_location and has_one_selection else "disabled"
        selection_buttons["inventory_suppliers"].configure(state=state)

    def update_tables(*_args: Any) -> None:
        update_location_buttons()
        location_id = location_options.get(location_var.get())
        if location_id is None:
            budget_var.set("Budget: Select a location")
            update_inventory_supplier_button()
            return

        budget = location_budgets.get(location_var.get())
        if budget is None:
            budget_var.set("Budget: Not set")
        else:
            budget_var.set(f"Budget: ${budget:,.2f}")

        for tab_name, table in tables.items():
            cursor.execute(TABLE_QUERIES[tab_name], (location_id,))
            rows = cursor.fetchall()
            query_columns = [column[0] for column in cursor.description]
            hidden_columns = (
                {"_stock_quantity", "_stock_unit"}
                if tab_name == "Inventory"
                else set()
            )
            columns = [
                column
                for column in query_columns
                if column not in hidden_columns
            ]
            table.configure(columns=columns, show="headings")
            for column in columns:
                table.heading(column, text=column)
                table.column(column, width=120, anchor="center")
            if tab_name == "Inventory":
                table.tag_configure("low_stock", foreground="red")
            table.delete(*table.get_children())
            for row in rows:
                if tab_name == "Inventory":
                    quantity = row[query_columns.index("_stock_quantity")]
                    unit = row[query_columns.index("_stock_unit")]
                    threshold = LOW_STOCK_THRESHOLDS.get(unit)
                    is_low_stock = (
                        threshold is not None and quantity <= threshold
                    )
                    values = []
                    for column, value in zip(query_columns, row):
                        if column in hidden_columns:
                            continue
                        if column == "Ingredient" and is_low_stock:
                            value = f"{value} (low stock)"
                        values.append(value)
                    tags = ("low_stock",) if is_low_stock else ()
                    table.insert("", "end", values=values, tags=tags)
                else:
                    table.insert("", "end", values=row)

        update_menu_summary()
        update_inventory_supplier_button()

    tables["Menu"].bind("<<TreeviewSelect>>", update_menu_summary)
    tables["Inventory"].bind(
        "<<TreeviewSelect>>",
        update_inventory_supplier_button,
    )
    location_var.trace_add("write", update_tables)
    update_location_buttons()
    update_inventory_supplier_button()

    root.mainloop()


if __name__ == "__main__":
    main()
