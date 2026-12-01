"""Costing and inventory updates used by the order dialogs."""

import sqlite3
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List, Sequence, Tuple


RECIPE_UNITS_PER_INVENTORY_UNIT = {
    ("oz", "lbs"): 16,
    ("fl oz", "gallons"): 128,
    ("tbsp", "gallons"): 256,
    ("fl oz", "bottles"): 25,
    ("clove", "lbs"): 80,
    ("leaves", "lbs"): 800,
    ("each", "each"): 1,
}

RequestedItem = Tuple[int, str, str, Decimal]


def calculate_menu_item_cost(
    cursor: sqlite3.Cursor,
    menu_item_id: int,
    restaurant_id: int,
) -> Tuple[Decimal, Decimal]:
    """Return the ingredient cost and sale price for one restaurant menu item."""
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
        "IngredientUsage.unit, Inventory.unit, SupplierIngredients.price "
        "FROM MenuItems "
        "JOIN IngredientUsage ON IngredientUsage.recipeID = MenuItems.recipeID "
        "JOIN Ingredients ON Ingredients.id = IngredientUsage.ingredientID "
        "LEFT JOIN Inventory ON Inventory.ingredientID = Ingredients.id "
        "AND Inventory.restaurantID = MenuItems.restaurantID "
        "LEFT JOIN SupplierIngredients "
        "ON SupplierIngredients.ingredientID = Inventory.ingredientID "
        "AND SupplierIngredients.supplierID = Inventory.supplierID "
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


def subtract_recipe_inventory(
    cursor: sqlite3.Cursor,
    menu_item_id: int,
    restaurant_id: int,
) -> None:
    """Deduct the recipe's ingredient quantities from restaurant inventory."""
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
    usage_totals: Dict[Tuple[int, str], Tuple[str, Decimal]] = {}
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


def place_inventory_order(
    connection: sqlite3.Connection,
    cursor: sqlite3.Cursor,
    restaurant_id: int,
    requested_items: Sequence[RequestedItem],
) -> Tuple[Decimal, Decimal]:
    """Purchase the requested quantities and deduct their cost from the budget."""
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
        updates: List[Tuple[str, int]] = []
        for inventory_id, name, expected_unit, quantity in requested_items:
            cursor.execute(
                "SELECT Inventory.quantity, Inventory.unit, "
                "SupplierIngredients.price "
                "FROM Inventory "
                "JOIN SupplierIngredients "
                "ON SupplierIngredients.supplierID = Inventory.supplierID "
                "AND SupplierIngredients.ingredientID = Inventory.ingredientID "
                "WHERE Inventory.id = ? AND Inventory.restaurantID = ?",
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
        connection.commit()
    except (sqlite3.Error, ValueError):
        connection.rollback()
        raise

    return total_cost, updated_budget
