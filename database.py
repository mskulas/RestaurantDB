"""SQLite setup, supplier-price migration, and restaurant table queries."""

import sqlite3
from decimal import Decimal
from typing import Dict, Tuple


_PRICE_OVERRIDES = {
    ("Brooklyn Meat and Dairy", "Butter"): Decimal("4.80"),
}

LOW_STOCK_THRESHOLDS = {
    "lbs": 20,
    "gallons": 20,
    "bottles": 20,
    "each": 20,
}

TABLE_QUERIES: Dict[str, str] = {
    "Inventory": (
        'SELECT Inventory.id AS "Inventory ID", '
        'Ingredients.name AS "Ingredient", Suppliers.name AS "Supplier", '
        'printf(\'%.1f %s\', Inventory.quantity, Inventory.unit) AS "Quantity", '
        'printf(\'$%.2f\', SupplierIngredients.price) AS "Price per Unit", '
        'Inventory.quantity AS "_stock_quantity", '
        'Inventory.unit AS "_stock_unit" '
        "FROM Inventory "
        "JOIN Ingredients ON Ingredients.id = Inventory.ingredientID "
        "JOIN Suppliers ON Suppliers.id = Inventory.supplierID "
        "JOIN SupplierIngredients "
        "ON SupplierIngredients.supplierID = Inventory.supplierID "
        "AND SupplierIngredients.ingredientID = Inventory.ingredientID "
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


def migrate_supplier_pricing(
    connection: sqlite3.Connection,
    cursor: sqlite3.Cursor,
) -> None:
    """Create supplier-level prices and preserve the original inventory prices."""
    try:
        cursor.execute("BEGIN IMMEDIATE")
        cursor.execute(
            "CREATE TABLE IF NOT EXISTS SupplierIngredients ("
            "supplierID INTEGER NOT NULL, "
            "ingredientID INTEGER NOT NULL, "
            "unit VARCHAR(10) NOT NULL, "
            "price NUMERIC(10, 2) NOT NULL, "
            "PRIMARY KEY (supplierID, ingredientID), "
            "FOREIGN KEY (supplierID) REFERENCES Suppliers(id), "
            "FOREIGN KEY (ingredientID) REFERENCES Ingredients(id))"
        )
        cursor.execute(
            "CREATE TABLE IF NOT EXISTS LegacyInventoryPrices ("
            "inventoryID INTEGER NOT NULL PRIMARY KEY, "
            "restaurantID INTEGER NOT NULL, "
            "ingredientID INTEGER NOT NULL, "
            "supplierID INTEGER NOT NULL, "
            "unit VARCHAR(10) NOT NULL, "
            "price NUMERIC(10, 2) NOT NULL)"
        )
        cursor.execute(
            "INSERT OR IGNORE INTO LegacyInventoryPrices "
            "(inventoryID, restaurantID, ingredientID, supplierID, unit, price) "
            "SELECT id, restaurantID, ingredientID, supplierID, unit, price "
            "FROM Inventory"
        )
        cursor.execute(
            "SELECT Inventory.supplierID, Inventory.ingredientID, "
            "Suppliers.name, Ingredients.name, Inventory.unit, "
            "MIN(Inventory.price), MAX(Inventory.price), "
            "COUNT(DISTINCT Inventory.unit) "
            "FROM Inventory "
            "JOIN Suppliers ON Suppliers.id = Inventory.supplierID "
            "JOIN Ingredients ON Ingredients.id = Inventory.ingredientID "
            "GROUP BY Inventory.supplierID, Inventory.ingredientID"
        )
        supplier_prices = cursor.fetchall()
        for (
            supplier_id,
            ingredient_id,
            supplier_name,
            ingredient_name,
            unit,
            minimum_price,
            maximum_price,
            unit_count,
        ) in supplier_prices:
            cursor.execute(
                "SELECT 1 FROM SupplierIngredients "
                "WHERE supplierID = ? AND ingredientID = ?",
                (supplier_id, ingredient_id),
            )
            if cursor.fetchone() is not None:
                continue
            if unit_count != 1:
                raise ValueError(
                    f"{supplier_name} has multiple inventory units for "
                    f"{ingredient_name}; supplier pricing cannot be migrated."
                )

            minimum_price = Decimal(str(minimum_price))
            maximum_price = Decimal(str(maximum_price))
            if minimum_price != maximum_price:
                price = _PRICE_OVERRIDES.get(
                    (supplier_name, ingredient_name)
                )
                cursor.execute(
                    "SELECT DISTINCT price FROM Inventory "
                    "WHERE supplierID = ? AND ingredientID = ?",
                    (supplier_id, ingredient_id),
                )
                observed_prices = {
                    Decimal(str(row[0])) for row in cursor.fetchall()
                }
                if price not in observed_prices:
                    formatted_prices = ", ".join(
                        f"${value:,.2f}" for value in sorted(observed_prices)
                    )
                    raise ValueError(
                        f"{supplier_name} has conflicting prices for "
                        f"{ingredient_name}: {formatted_prices}. "
                        "Resolve this conflict before continuing."
                    )
            else:
                price = minimum_price

            cursor.execute(
                "INSERT INTO SupplierIngredients "
                "(supplierID, ingredientID, unit, price) VALUES (?, ?, ?, ?)",
                (supplier_id, ingredient_id, unit, str(price)),
            )

        cursor.execute(
            "UPDATE Inventory SET price = ("
            "SELECT SupplierIngredients.price FROM SupplierIngredients "
            "WHERE SupplierIngredients.supplierID = Inventory.supplierID "
            "AND SupplierIngredients.ingredientID = Inventory.ingredientID) "
            "WHERE EXISTS (SELECT 1 FROM SupplierIngredients "
            "WHERE SupplierIngredients.supplierID = Inventory.supplierID "
            "AND SupplierIngredients.ingredientID = Inventory.ingredientID)"
        )
        connection.commit()
    except (sqlite3.Error, ValueError):
        connection.rollback()
        raise


def connect_database() -> Tuple[sqlite3.Connection, sqlite3.Cursor]:
    """Open the app database and apply its idempotent pricing migration."""
    connection = sqlite3.connect("restaurantdb.sqlite")
    cursor = connection.cursor()
    migrate_supplier_pricing(connection, cursor)
    return connection, cursor
