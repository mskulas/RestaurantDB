import tkinter
import sqlite3
import tkinter.ttk
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from tkinter import messagebox

# connect to restaurantdb.sqlite
conn = sqlite3.connect('restaurantdb.sqlite')

# create cursor object
cursor = conn.cursor()

# get all restaurant locations from the database
cursor.execute("SELECT id, location, budget FROM Restaurants ORDER BY location")
locations = cursor.fetchall()

# sql queries for each tab
queries = {
    "Inventory": (
        'SELECT Inventory.id AS "Inventory ID", '
        'Ingredients.name AS "Ingredient", Suppliers.name AS "Supplier", '
        'printf(\'%.1f %s\', Inventory.quantity, Inventory.unit) AS "Quantity", '
        'printf(\'$%.2f\', Inventory.price) AS "Price per Unit", '
        'Inventory.quantity AS "_stock_quantity", '
        'Inventory.unit AS "_stock_unit" '
        "FROM Inventory "
        "JOIN Ingredients ON Ingredients.id = Inventory.ingredientID "
        "JOIN Suppliers ON Suppliers.id = Inventory.supplierID "
        "WHERE Inventory.restaurantID = ? ORDER BY Ingredients.name"
    ),
    "Staff": (
        'SELECT Employees.id AS "Employee ID", '
        'Employees.name AS "Employee", Employees.role AS "Role" '
        "FROM Employees "
        "WHERE Employees.restaurantID = ? ORDER BY Employees.name"
    ),
    "Suppliers": (
        'SELECT DISTINCT Suppliers.id AS "Supplier ID", '
        'Suppliers.name AS "Supplier", Suppliers.location AS "Location" '
        "FROM Suppliers "
        "JOIN Inventory ON Inventory.supplierID = Suppliers.id "
        "WHERE Inventory.restaurantID = ? ORDER BY Suppliers.name"
    ),
    "Menu": (
        'SELECT MenuItems.id AS "Menu Item ID", Recipes.name AS "Menu Item", '
        'printf(\'$%.2f\', MenuItems.price) AS "Price" '
        "FROM MenuItems "
        "JOIN Recipes ON Recipes.id = MenuItems.recipeID "
        "WHERE MenuItems.restaurantID = ? ORDER BY Recipes.name"
    ),
    "Order History": (
        'SELECT DishesMade.id AS "Order ID", '
        'Recipes.name AS "Menu Item", DishesMade.date AS "Date", '
        'COALESCE(DishesMade.customerName, \'WASTED\') AS "Customer" '
        "FROM DishesMade "
        "JOIN MenuItems ON MenuItems.id = DishesMade.menuItemID "
        "JOIN Recipes ON Recipes.id = MenuItems.recipeID "
        "WHERE DishesMade.restaurantID = ? ORDER BY DishesMade.date"
    ),
}

# Recipe units per inventory-priced unit, including the agreed conversions.
RECIPE_UNITS_PER_INVENTORY_UNIT = {
    ("oz", "lbs"): 16,
    ("fl oz", "gallons"): 128,
    ("tbsp", "gallons"): 256,
    ("fl oz", "bottles"): 25,
    ("clove", "lbs"): 80,
    ("leaves", "lbs"): 800,
    ("each", "each"): 1,
}

LOW_STOCK_THRESHOLDS = {
    "lbs": 20,
    "gallons": 20,
    "bottles": 20,
    "each": 20,
}

# set up the gui window
root = tkinter.Tk()
root.title("Restaurant Management System")
root.geometry("800x600")
root.configure(
    bg="#f0f0f0",
)

# Title
title_label = tkinter.Label(
    root,
    text="Restaurant Inventory Management System",
    font=("Helvetica", 24, "bold"),
    bg="#f0f0f0",
)
title_label.pack(pady=20)

# dropdown menu for selecting a location
# use the ID as the stored value, while showing the name in the menu.
location_options = {
    name: location_id for location_id, name, _budget in locations
}
location_budgets = {
    name: budget for _location_id, name, budget in locations
}

location_var = tkinter.StringVar(value="Select a Location")
location_dropdown = tkinter.OptionMenu(
    root, location_var, *location_options.keys()
)
location_dropdown.pack(pady=10)
budget_var = tkinter.StringVar(value="Budget: Select a location")
tkinter.ttk.Label(
    root,
    textvariable=budget_var,
    font=("Helvetica", 12, "bold"),
).pack(pady=(0, 8))


def calculate_menu_item_cost(menu_item_id, restaurant_id):
    cursor.execute(
        "SELECT price FROM MenuItems WHERE id = ? AND restaurantID = ?",
        (menu_item_id, restaurant_id),
    )
    menu_item = cursor.fetchone()
    if menu_item is None:
        raise ValueError("The selected menu item is no longer available.")
    sale_price = Decimal(str(menu_item[0]))

    cursor.execute(
        "SELECT Ingredients.name, IngredientUsage.quantity, "
        "IngredientUsage.unit, Inventory.unit, Inventory.price "
        "FROM MenuItems "
        "JOIN IngredientUsage ON IngredientUsage.recipeID = MenuItems.recipeID "
        "JOIN Ingredients ON Ingredients.id = IngredientUsage.ingredientID "
        "LEFT JOIN Inventory ON Inventory.ingredientID = Ingredients.id "
        "AND Inventory.restaurantID = MenuItems.restaurantID "
        "WHERE MenuItems.id = ? AND MenuItems.restaurantID = ? "
        "ORDER BY Ingredients.name",
        (menu_item_id, restaurant_id),
    )
    ingredients = cursor.fetchall()
    if not ingredients:
        raise ValueError("This menu item has no ingredient quantities.")

    ingredient_cost = Decimal("0")
    for name, quantity, recipe_unit, inventory_unit, unit_price in ingredients:
        if inventory_unit is None or unit_price is None:
            raise ValueError(f"No inventory price is available for {name}.")

        conversion = RECIPE_UNITS_PER_INVENTORY_UNIT.get(
            (recipe_unit, inventory_unit)
        )
        if conversion is None:
            raise ValueError(
                f"No conversion is defined for {name}: "
                f"{recipe_unit} to {inventory_unit}."
            )

        ingredient_cost += (
            Decimal(str(quantity))
            * Decimal(str(unit_price))
            / Decimal(conversion)
        )

    return (
        ingredient_cost.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
        sale_price.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
    )


def subtract_recipe_inventory(menu_item_id, restaurant_id):
    cursor.execute(
        "SELECT recipeID FROM MenuItems WHERE id = ? AND restaurantID = ?",
        (menu_item_id, restaurant_id),
    )
    menu_item = cursor.fetchone()
    if menu_item is None:
        raise ValueError("The selected menu item is no longer available.")

    cursor.execute(
        "SELECT IngredientUsage.ingredientID, Ingredients.name, "
        "IngredientUsage.quantity, IngredientUsage.unit "
        "FROM IngredientUsage "
        "JOIN Ingredients ON Ingredients.id = IngredientUsage.ingredientID "
        "WHERE IngredientUsage.recipeID = ?",
        (menu_item[0],),
    )
    usage_totals = {}
    for ingredient_id, name, quantity, recipe_unit in cursor.fetchall():
        key = (ingredient_id, recipe_unit)
        previous_name, previous_quantity = usage_totals.get(
            key, (name, Decimal("0"))
        )
        usage_totals[key] = (
            previous_name,
            previous_quantity + Decimal(str(quantity)),
        )

    if not usage_totals:
        raise ValueError("This menu item has no ingredient quantities.")

    for (ingredient_id, recipe_unit), (name, recipe_quantity) in usage_totals.items():
        cursor.execute(
            "SELECT id, quantity, unit FROM Inventory "
            "WHERE restaurantID = ? AND ingredientID = ?",
            (restaurant_id, ingredient_id),
        )
        inventory_rows = cursor.fetchall()
        if len(inventory_rows) != 1:
            raise ValueError(
                f"Expected one inventory record for {name}; "
                f"found {len(inventory_rows)}."
            )

        inventory_id, stock_quantity, inventory_unit = inventory_rows[0]
        conversion = RECIPE_UNITS_PER_INVENTORY_UNIT.get(
            (recipe_unit, inventory_unit)
        )
        if conversion is None:
            raise ValueError(
                f"No conversion is defined for {name}: "
                f"{recipe_unit} to {inventory_unit}."
            )

        quantity_to_deduct = recipe_quantity / Decimal(conversion)
        remaining_quantity = Decimal(str(stock_quantity)) - quantity_to_deduct
        if remaining_quantity < 0:
            raise ValueError(
                f"Insufficient {name}: need {quantity_to_deduct:f} "
                f"{inventory_unit}, have {stock_quantity}."
            )

        cursor.execute(
            "UPDATE Inventory SET quantity = ? WHERE id = ?",
            (str(remaining_quantity), inventory_id),
        )


def open_order_form():
    restaurant_id = location_options.get(location_var.get())
    if restaurant_id is None:
        messagebox.showwarning(
            "Select a Location",
            "Select a restaurant before adding an order.",
            parent=root,
        )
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

    def save_order():
        menu_item_index = menu_item_dropdown.current()
        if menu_item_index < 0:
            messagebox.showerror(
                "Select a Menu Item",
                "Choose a menu item for this order.",
                parent=form,
            )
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
            subtract_recipe_inventory(menu_item_id, restaurant_id)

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
            conn.commit()
        except (sqlite3.Error, ValueError) as error:
            conn.rollback()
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

    tkinter.ttk.Button(form, text="Save Order", command=save_order).grid(
        row=3, column=0, columnspan=2, pady=10
    )


def place_inventory_order(restaurant_id, requested_items):
    try:
        cursor.execute("BEGIN IMMEDIATE")
        cursor.execute(
            "SELECT budget FROM Restaurants WHERE id = ?",
            (restaurant_id,),
        )
        budget_row = cursor.fetchone()
        if budget_row is None or budget_row[0] is None:
            raise ValueError("A budget has not been set for this restaurant.")

        current_budget = Decimal(str(budget_row[0]))
        total_cost = Decimal("0")
        updates = []
        for inventory_id, name, expected_unit, quantity in requested_items:
            cursor.execute(
                "SELECT quantity, unit, price FROM Inventory "
                "WHERE id = ? AND restaurantID = ?",
                (inventory_id, restaurant_id),
            )
            inventory_row = cursor.fetchone()
            if inventory_row is None:
                raise ValueError(
                    f"{name} is no longer in this restaurant's inventory."
                )

            current_quantity, current_unit, unit_price = inventory_row
            if current_unit != expected_unit:
                raise ValueError(
                    f"The unit for {name} changed. Close and reopen this form."
                )

            unit_price = Decimal(str(unit_price))
            if unit_price < 0:
                raise ValueError(f"{name} has an invalid negative unit price.")
            total_cost += quantity * unit_price
            updates.append(
                (
                    str(Decimal(str(current_quantity)) + quantity),
                    inventory_id,
                )
            )

        total_cost = total_cost.quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP,
        )
        if total_cost > current_budget:
            raise ValueError(
                f"Insufficient budget. This order costs ${total_cost:,.2f}; "
                f"available budget is ${current_budget:,.2f}."
            )

        updated_budget = (current_budget - total_cost).quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP,
        )
        for quantity, inventory_id in updates:
            cursor.execute(
                "UPDATE Inventory SET quantity = ? WHERE id = ?",
                (quantity, inventory_id),
            )
            if cursor.rowcount != 1:
                raise ValueError("An inventory item could not be updated.")
        cursor.execute(
            "UPDATE Restaurants SET budget = ? WHERE id = ?",
            (str(updated_budget), restaurant_id),
        )
        if cursor.rowcount != 1:
            raise ValueError("The restaurant budget could not be updated.")
        conn.commit()
    except (sqlite3.Error, ValueError):
        conn.rollback()
        raise

    return total_cost, updated_budget


def open_inventory_order_form():
    restaurant_id = location_options.get(location_var.get())
    if restaurant_id is None:
        messagebox.showwarning(
            "Select a Location",
            "Select a restaurant before ordering inventory.",
            parent=root,
        )
        return

    cursor.execute(
        "SELECT Inventory.id, Ingredients.name, Inventory.unit, Inventory.price "
        "FROM Inventory "
        "JOIN Ingredients ON Ingredients.id = Inventory.ingredientID "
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
        text="Enter quantities in the listed units. Use 0 for items not being ordered.",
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

    def submit_inventory_order():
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


# table to display information with tabs for inventory, staff, suppliers, menu, and orders
tab_control = tkinter.ttk.Notebook(root)
tab_control.pack(fill="both", expand=True, padx=10, pady=10)
tabs = ["Inventory", "Staff", "Suppliers", "Menu", "Order History"]
tables = {}
menu_summary_vars = {}

for tab in tabs:
    tab_frame = tkinter.Frame(tab_control, bg="#f0f0f0")
    tab_control.add(tab_frame, text=tab)
    if tab == "Inventory":
        tkinter.ttk.Button(
            tab_frame,
            text="Order Ingredients",
            command=open_inventory_order_form,
        ).pack(anchor="w", padx=10, pady=5)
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
                row=0, column=column, padx=12, pady=(6, 2)
            )
            menu_summary_vars[key] = tkinter.StringVar(
                value="Select a menu item"
            )
            tkinter.ttk.Label(
                summary_frame,
                textvariable=menu_summary_vars[key],
            ).grid(row=1, column=column, padx=12, pady=(2, 6))
    if tab == "Order History":
        tkinter.ttk.Button(
            tab_frame,
            text="Add Order",
            command=open_order_form,
        ).pack(anchor="w", padx=10, pady=5)
    table = tkinter.ttk.Treeview(tab_frame)
    table.pack(fill="both", expand=True)
    tables[tab] = table


def update_menu_summary(_event=None):
    selected_items = tables["Menu"].selection()
    restaurant_id = location_options.get(location_var.get())
    if not selected_items or restaurant_id is None:
        for variable in menu_summary_vars.values():
            variable.set("Select a menu item")
        return

    menu_item_id = int(tables["Menu"].item(selected_items[0], "values")[0])
    try:
        ingredient_cost, menu_price = calculate_menu_item_cost(
            menu_item_id, restaurant_id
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
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    menu_summary_vars["ingredient_cost"].set(f"${ingredient_cost:,.2f}")
    menu_summary_vars["menu_price"].set(f"${menu_price:,.2f}")
    menu_summary_vars["profit"].set(f"${profit:,.2f}")


def update_tables(*_args):
    location_id = location_options.get(location_var.get())
    if location_id is None:
        budget_var.set("Budget: Select a location")
        return

    budget = location_budgets.get(location_var.get())
    if budget is None:
        budget_var.set("Budget: Not set")
    else:
        budget_var.set(f"Budget: ${budget:,.2f}")

    for tab_name, table in tables.items():
        cursor.execute(queries[tab_name], (location_id,))
        rows = cursor.fetchall()
        query_columns = [column[0] for column in cursor.description]
        hidden_columns = (
            {"_stock_quantity", "_stock_unit"}
            if tab_name == "Inventory"
            else set()
        )
        columns = [
            column for column in query_columns if column not in hidden_columns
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
                is_low_stock = threshold is not None and quantity <= threshold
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


tables["Menu"].bind("<<TreeviewSelect>>", update_menu_summary)
location_var.trace_add("write", update_tables)

# run the main loop
root.mainloop()