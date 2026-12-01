"""Tkinter dialogs for orders, inventory purchasing, and supplier changes."""

import sqlite3
import tkinter
import tkinter.ttk
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from tkinter import messagebox
from typing import Any, Callable, Dict

from operations import (
    calculate_menu_item_cost,
    place_inventory_order,
    subtract_recipe_inventory,
)


def open_order_form(
    root: tkinter.Misc,
    cursor: sqlite3.Cursor,
    connection: sqlite3.Connection,
    location_var: tkinter.StringVar,
    location_options: Dict[str, int],
    location_budgets: Dict[str, Any],
    update_tables: Callable[..., None],
) -> None:
    """Open the form for recording a menu-item sale or waste."""
    restaurant_id = location_options.get(location_var.get())
    if restaurant_id is None:
        return

    cursor.execute(
        "SELECT MenuItems.id, Recipes.name "
        "FROM MenuItems "
        "JOIN Recipes ON Recipes.id = MenuItems.recipeID "
        "WHERE MenuItems.restaurantID = ? ORDER BY Recipes.name",
        (restaurant_id,),
    )
    menu_items = cursor.fetchall()
    if not menu_items:
        messagebox.showerror(
            "No Menu Items",
            "This restaurant has no menu items to add to an order.",
            parent=root,
        )
        return

    form = tkinter.Toplevel(root)
    form.title("Add Order")
    form.resizable(False, False)
    form.transient(root)
    form.grab_set()

    tkinter.ttk.Label(form, text="Menu Item").grid(
        row=0, column=0, padx=10, pady=10, sticky="w"
    )
    menu_item_var = tkinter.StringVar(value=menu_items[0][1])
    menu_item_dropdown = tkinter.ttk.Combobox(
        form,
        textvariable=menu_item_var,
        values=[name for _, name in menu_items],
        state="readonly",
        width=30,
    )
    menu_item_dropdown.grid(row=0, column=1, padx=10, pady=10)

    tkinter.ttk.Label(form, text="Date (YYYY-MM-DD)").grid(
        row=1, column=0, padx=10, pady=10, sticky="w"
    )
    date_entry = tkinter.ttk.Entry(form, width=33)
    date_entry.insert(0, date.today().isoformat())
    date_entry.grid(row=1, column=1, padx=10, pady=10)

    tkinter.ttk.Label(form, text="Customer (blank for WASTED)").grid(
        row=2, column=0, padx=10, pady=10, sticky="w"
    )
    customer_entry = tkinter.ttk.Entry(form, width=33)
    customer_entry.grid(row=2, column=1, padx=10, pady=10)

    def save_order() -> None:
        menu_item_index = menu_item_dropdown.current()
        if menu_item_index < 0:
            return

        date_text = date_entry.get().strip()
        try:
            order_date = date.fromisoformat(date_text)
        except ValueError:
            messagebox.showerror(
                "Invalid Date",
                "Enter a valid date in YYYY-MM-DD format.",
                parent=form,
            )
            return
        if order_date.isoformat() != date_text:
            messagebox.showerror(
                "Invalid Date",
                "Enter a valid date in YYYY-MM-DD format.",
                parent=form,
            )
            return

        customer_name = customer_entry.get().strip() or None
        if customer_name is not None and len(customer_name) > 50:
            messagebox.showerror(
                "Customer Name Too Long",
                "Customer names must be 50 characters or fewer.",
                parent=form,
            )
            return

        try:
            cursor.execute("BEGIN IMMEDIATE")
            menu_item_id = menu_items[menu_item_index][0]
            ingredient_cost, menu_price = calculate_menu_item_cost(
                cursor,
                menu_item_id,
                restaurant_id,
            )
            cursor.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM DishesMade")
            order_id = cursor.fetchone()[0]
            cursor.execute(
                "INSERT INTO DishesMade "
                "(id, restaurantID, menuItemID, date, customerName) "
                "VALUES (?, ?, ?, ?, ?)",
                (
                    order_id,
                    restaurant_id,
                    menu_item_id,
                    order_date.isoformat(),
                    customer_name,
                ),
            )
            subtract_recipe_inventory(cursor, menu_item_id, restaurant_id)

            cursor.execute(
                "SELECT budget FROM Restaurants WHERE id = ?",
                (restaurant_id,),
            )
            budget_row = cursor.fetchone()
            if budget_row is None or budget_row[0] is None:
                raise ValueError("A budget has not been set for this restaurant.")
            current_budget = Decimal(str(budget_row[0]))
            revenue = menu_price if customer_name is not None else Decimal("0")
            updated_budget = (
                current_budget - ingredient_cost + revenue
            ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            cursor.execute(
                "UPDATE Restaurants SET budget = ? WHERE id = ?",
                (str(updated_budget), restaurant_id),
            )
            connection.commit()
        except (sqlite3.Error, ValueError) as error:
            connection.rollback()
            messagebox.showerror(
                "Could Not Add Order",
                str(error),
                parent=form,
            )
            return

        location_budgets[location_var.get()] = updated_budget
        update_tables()
        form.destroy()
        messagebox.showinfo(
            "Order Added",
            f"Order {order_id} was added successfully.",
            parent=root,
        )

    save_button = tkinter.ttk.Button(
        form,
        text="Save Order",
        command=save_order,
        state="disabled",
    )
    save_button.grid(row=3, column=0, columnspan=2, pady=10)

    def update_save_button(_event: Any = None) -> None:
        state = "normal" if menu_item_dropdown.current() >= 0 else "disabled"
        save_button.configure(state=state)

    menu_item_dropdown.bind("<<ComboboxSelected>>", update_save_button)
    update_save_button()


def open_ingredient_suppliers(
    root: tkinter.Misc,
    cursor: sqlite3.Cursor,
    connection: sqlite3.Connection,
    location_var: tkinter.StringVar,
    location_options: Dict[str, int],
    inventory_table: tkinter.ttk.Treeview,
    update_tables: Callable[..., None],
) -> None:
    """Show suppliers for one ingredient and allow changing its supplier."""
    restaurant_name = location_var.get()
    restaurant_id = location_options.get(restaurant_name)
    if restaurant_id is None:
        return

    selected_items = inventory_table.selection()
    if len(selected_items) != 1:
        return

    inventory_id = int(inventory_table.item(selected_items[0], "values")[0])
    try:
        cursor.execute(
            "SELECT Ingredients.id, Ingredients.name "
            "FROM Inventory "
            "JOIN Ingredients ON Ingredients.id = Inventory.ingredientID "
            "WHERE Inventory.id = ? AND Inventory.restaurantID = ?",
            (inventory_id, restaurant_id),
        )
        ingredient = cursor.fetchone()
        if ingredient is None:
            raise ValueError("The selected ingredient is no longer available.")

        ingredient_id, ingredient_name = ingredient
        cursor.execute(
            "SELECT Suppliers.id, Suppliers.name, "
            "Suppliers.location, SupplierIngredients.price "
            "FROM SupplierIngredients "
            "JOIN Suppliers "
            "ON Suppliers.id = SupplierIngredients.supplierID "
            "WHERE SupplierIngredients.ingredientID = ? "
            "ORDER BY Suppliers.name, Suppliers.location",
            (ingredient_id,),
        )
        suppliers = cursor.fetchall()
    except (sqlite3.Error, ValueError) as error:
        messagebox.showerror(
            "Could Not Load Suppliers",
            str(error),
            parent=root,
        )
        return

    window = tkinter.Toplevel(root)
    window.title(f"Suppliers for {ingredient_name}")
    window.geometry("650x350")
    window.transient(root)

    tkinter.ttk.Label(
        window,
        text=f"Suppliers of {ingredient_name} across all restaurants",
    ).pack(anchor="w", padx=12, pady=10)

    if not suppliers:
        tkinter.ttk.Label(
            window,
            text="No suppliers are recorded for this ingredient.",
        ).pack(anchor="w", padx=12, pady=8)
        return

    table_frame = tkinter.ttk.Frame(window)
    table_frame.pack(fill="both", expand=True, padx=12, pady=(0, 12))
    supplier_table = tkinter.ttk.Treeview(
        table_frame,
        columns=("Supplier", "Supplier Location", "Price per Unit"),
        show="headings",
    )
    for column, width in (
        ("Supplier", 190),
        ("Supplier Location", 190),
        ("Price per Unit", 110),
    ):
        supplier_table.heading(column, text=column)
        supplier_table.column(column, width=width, anchor="w")
    scrollbar = tkinter.ttk.Scrollbar(
        table_frame,
        orient="vertical",
        command=supplier_table.yview,
    )
    supplier_table.configure(yscrollcommand=scrollbar.set)
    supplier_table.pack(side="left", fill="both", expand=True)
    scrollbar.pack(side="right", fill="y")
    supplier_ids = {}
    for supplier_id, name, location, price in suppliers:
        row_id = supplier_table.insert(
            "",
            "end",
            values=(name, location, f"${price:,.2f}"),
        )
        supplier_ids[row_id] = (supplier_id, name, price)

    def set_supplier() -> None:
        selected_supplier_rows = supplier_table.selection()
        if len(selected_supplier_rows) != 1:
            return

        supplier_id, supplier_name, price = supplier_ids[
            selected_supplier_rows[0]
        ]
        try:
            cursor.execute(
                "UPDATE Inventory SET supplierID = ?, price = ? "
                "WHERE restaurantID = ? AND ingredientID = ?",
                (supplier_id, str(price), restaurant_id, ingredient_id),
            )
            if cursor.rowcount != 1:
                raise ValueError(
                    "The ingredient is no longer available at "
                    f"{restaurant_name}."
                )
            connection.commit()
        except (sqlite3.Error, ValueError) as error:
            connection.rollback()
            messagebox.showerror(
                "Could Not Set Supplier",
                str(error),
                parent=window,
            )
            return

        update_tables()
        messagebox.showinfo(
            "Supplier Updated",
            f"{supplier_name} is now the supplier for {ingredient_name} "
            f"at {restaurant_name}.",
            parent=window,
        )

    set_supplier_button = tkinter.ttk.Button(
        window,
        text="Set Supplier",
        command=set_supplier,
        state="disabled",
    )
    set_supplier_button.pack(anchor="e", padx=12, pady=(0, 12))

    def update_set_supplier_button(_event: Any = None) -> None:
        state = (
            "normal"
            if len(supplier_table.selection()) == 1
            else "disabled"
        )
        set_supplier_button.configure(state=state)

    supplier_table.bind("<<TreeviewSelect>>", update_set_supplier_button)
    update_set_supplier_button()


def open_inventory_order_form(
    root: tkinter.Misc,
    cursor: sqlite3.Cursor,
    connection: sqlite3.Connection,
    location_var: tkinter.StringVar,
    location_options: Dict[str, int],
    location_budgets: Dict[str, Any],
    update_tables: Callable[..., None],
) -> None:
    """Open a form for ordering quantities of the restaurant's ingredients."""
    restaurant_id = location_options.get(location_var.get())
    if restaurant_id is None:
        return

    cursor.execute(
        "SELECT Inventory.id, Ingredients.name, Inventory.unit, "
        "SupplierIngredients.price "
        "FROM Inventory "
        "JOIN Ingredients ON Ingredients.id = Inventory.ingredientID "
        "JOIN SupplierIngredients "
        "ON SupplierIngredients.supplierID = Inventory.supplierID "
        "AND SupplierIngredients.ingredientID = Inventory.ingredientID "
        "WHERE Inventory.restaurantID = ? ORDER BY Ingredients.name",
        (restaurant_id,),
    )
    inventory_items = cursor.fetchall()
    if not inventory_items:
        messagebox.showerror(
            "No Inventory Items",
            "This restaurant has no ingredients to order.",
            parent=root,
        )
        return

    form = tkinter.Toplevel(root)
    form.title("Order Inventory")
    form.geometry("600x600")
    form.transient(root)
    form.grab_set()

    tkinter.ttk.Label(
        form,
        text=(
            "Enter quantities in the listed units. "
            "Use 0 for items not being ordered."
        ),
    ).pack(anchor="w", padx=12, pady=(10, 4))

    content = tkinter.ttk.Frame(form)
    content.pack(fill="both", expand=True, padx=12, pady=8)
    canvas = tkinter.Canvas(content, highlightthickness=0)
    scrollbar = tkinter.ttk.Scrollbar(
        content,
        orient="vertical",
        command=canvas.yview,
    )
    canvas.configure(yscrollcommand=scrollbar.set)
    canvas.pack(side="left", fill="both", expand=True)
    scrollbar.pack(side="right", fill="y")

    item_frame = tkinter.ttk.Frame(canvas)
    canvas_window = canvas.create_window(
        (0, 0),
        window=item_frame,
        anchor="nw",
    )
    item_frame.bind(
        "<Configure>",
        lambda _event: canvas.configure(scrollregion=canvas.bbox("all")),
    )
    canvas.bind(
        "<Configure>",
        lambda event: canvas.itemconfigure(canvas_window, width=event.width),
    )

    headers = ("Ingredient", "Order Quantity", "Unit", "Price per Unit")
    for column, heading in enumerate(headers):
        tkinter.ttk.Label(item_frame, text=heading).grid(
            row=0, column=column, padx=8, pady=6, sticky="w"
        )

    quantity_entries = []
    for row_index, (inventory_id, name, unit, price) in enumerate(
        inventory_items,
        start=1,
    ):
        tkinter.ttk.Label(item_frame, text=name).grid(
            row=row_index, column=0, padx=8, pady=4, sticky="w"
        )
        quantity_entry = tkinter.ttk.Entry(item_frame, width=14)
        quantity_entry.insert(0, "0")
        quantity_entry.grid(
            row=row_index,
            column=1,
            padx=8,
            pady=4,
            sticky="w",
        )
        tkinter.ttk.Label(item_frame, text=unit).grid(
            row=row_index, column=2, padx=8, pady=4, sticky="w"
        )
        tkinter.ttk.Label(item_frame, text=f"${price:,.2f}").grid(
            row=row_index, column=3, padx=8, pady=4, sticky="w"
        )
        quantity_entries.append(
            (inventory_id, name, unit, quantity_entry)
        )

    def submit_inventory_order() -> None:
        requested_items = []
        for inventory_id, name, unit, quantity_entry in quantity_entries:
            value = quantity_entry.get().strip()
            if not value:
                continue
            try:
                quantity = Decimal(value)
            except InvalidOperation:
                messagebox.showerror(
                    "Invalid Quantity",
                    f"Enter a valid quantity for {name}.",
                    parent=form,
                )
                return
            if not quantity.is_finite() or quantity < 0:
                messagebox.showerror(
                    "Invalid Quantity",
                    f"Quantity for {name} must be a non-negative number.",
                    parent=form,
                )
                return
            if quantity > 0:
                requested_items.append((inventory_id, name, unit, quantity))

        if not requested_items:
            messagebox.showwarning(
                "No Items Selected",
                "Enter a quantity greater than 0 for at least one ingredient.",
                parent=form,
            )
            return

        try:
            total_cost, updated_budget = place_inventory_order(
                connection,
                cursor,
                restaurant_id,
                requested_items,
            )
        except (sqlite3.Error, ValueError) as error:
            messagebox.showerror(
                "Could Not Order Inventory",
                str(error),
                parent=form,
            )
            return

        location_budgets[location_var.get()] = updated_budget
        update_tables()
        form.destroy()
        messagebox.showinfo(
            "Inventory Ordered",
            f"Inventory was updated. Total cost: ${total_cost:,.2f}.",
            parent=root,
        )

    buttons = tkinter.ttk.Frame(form)
    buttons.pack(fill="x", padx=12, pady=(0, 12))
    tkinter.ttk.Button(
        buttons,
        text="Submit Order",
        command=submit_inventory_order,
    ).pack(side="right")
    tkinter.ttk.Button(
        buttons,
        text="Cancel",
        command=form.destroy,
    ).pack(side="right", padx=(0, 8))
