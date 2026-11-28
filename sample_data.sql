PRAGMA foreign_keys = ON;
BEGIN;

INSERT INTO "Restaurants" ("id", "location") VALUES
  (1, 'Little Italy, Manhattan, NY'),
  (2, 'Park Slope, Brooklyn, NY'),
  (3, 'Astoria, Queens, NY');

INSERT INTO "Suppliers" ("id", "name", "location") VALUES
  (1, 'Manhattan Produce and Pantry', 'Manhattan, NY'),
  (2, 'Manhattan Meat and Dairy', 'Manhattan, NY'),
  (3, 'Manhattan Wine Merchant', 'Manhattan, NY'),
  (4, 'Park Slope Produce and Pantry', 'Park Slope, Brooklyn, NY'),
  (5, 'Brooklyn Meat and Dairy', 'Brooklyn, NY'),
  (6, 'Brooklyn Wine Merchant', 'Brooklyn, NY'),
  (7, 'Astoria Produce and Pantry', 'Astoria, Queens, NY'),
  (8, 'Queens Meat and Dairy', 'Queens, NY'),
  (9, 'Queens Wine Merchant', 'Queens, NY');

INSERT INTO "Ingredients" ("id", "name") VALUES
  (1, '00 flour'),
  (2, 'Spaghetti'),
  (3, 'Ground beef'),
  (4, 'Tomatoes'),
  (5, 'Yellow onions'),
  (6, 'Garlic'),
  (7, 'Extra-virgin olive oil'),
  (8, 'Chianti red wine'),
  (9, 'Mozzarella'),
  (10, 'Fresh basil'),
  (11, 'Chicken breast'),
  (12, 'Eggs'),
  (13, 'Italian breadcrumbs'),
  (14, 'Parmesan'),
  (15, 'Fettuccine'),
  (16, 'Heavy cream'),
  (17, 'Butter');

-- Prices are fictional USD per stated inventory unit.
WITH restaurant_suppliers ("restaurantID", "pantrySupplierID", "dairySupplierID", "wineSupplierID") AS (
  VALUES (1, 1, 2, 3), (2, 4, 5, 6), (3, 7, 8, 9)
),
ingredient_stock ("ingredientID", "quantity", "unit", "price", "supplierType") AS (
  VALUES
    (1, 80, 'lbs', 0.92, 'pantry'),
    (2, 60, 'lbs', 1.65, 'pantry'),
    (3, 40, 'lbs', 6.75, 'dairy'),
    (4, 70, 'lbs', 2.45, 'pantry'),
    (5, 24, 'lbs', 1.10, 'pantry'),
    (6, 10, 'lbs', 3.25, 'pantry'),
    (7, 8, 'gallons', 29.00, 'pantry'),
    (8, 24, 'bottles', 18.50, 'wine'),
    (9, 28, 'lbs', 5.80, 'dairy'),
    (10, 5, 'lbs', 8.00, 'pantry'),
    (11, 36, 'lbs', 4.65, 'dairy'),
    (12, 120, 'each', 0.32, 'dairy'),
    (13, 18, 'lbs', 2.20, 'pantry'),
    (14, 16, 'lbs', 9.40, 'dairy'),
    (15, 40, 'lbs', 1.70, 'pantry'),
    (16, 10, 'gallons', 12.50, 'dairy'),
    (17, 14, 'lbs', 4.80, 'dairy')
)
INSERT INTO "Inventory" ("id", "restaurantID", "ingredientID", "supplierID", "quantity", "unit", "price")
SELECT
  (r."restaurantID" - 1) * 100 + i."ingredientID",
  r."restaurantID",
  i."ingredientID",
  CASE i."supplierType"
    WHEN 'pantry' THEN r."pantrySupplierID"
    WHEN 'dairy' THEN r."dairySupplierID"
    ELSE r."wineSupplierID"
  END,
  i."quantity" - (r."restaurantID" - 1) * 2,
  i."unit",
  ROUND(i."price" + (r."restaurantID" - 1) * 0.10, 2)
FROM restaurant_suppliers AS r
CROSS JOIN ingredient_stock AS i;

INSERT INTO "Recipes" ("id", "name") VALUES
  (1, 'Spaghetti Bolognese'),
  (2, 'Margherita Pizza'),
  (3, 'Chicken Parmigiana'),
  (4, 'Fettuccine Alfredo');

-- Ingredient amounts are per plated serving; wine inventory is stocked by bottle.
INSERT INTO "IngredientUsage" ("id", "recipeID", "ingredientID", "quantity", "unit") VALUES
  (1, 1, 2, 4, 'oz'),
  (2, 1, 3, 4, 'oz'),
  (3, 1, 4, 6, 'oz'),
  (4, 1, 5, 1, 'oz'),
  (5, 1, 6, 1, 'clove'),
  (6, 1, 7, 1, 'tbsp'),
  (7, 1, 8, 2, 'fl oz'),
  (8, 1, 14, 1, 'oz'),
  (9, 2, 1, 8, 'oz'),
  (10, 2, 4, 4, 'oz'),
  (11, 2, 9, 5, 'oz'),
  (12, 2, 10, 5, 'leaves'),
  (13, 2, 7, 1, 'tbsp'),
  (14, 3, 11, 8, 'oz'),
  (15, 3, 1, 2, 'oz'),
  (16, 3, 12, 1, 'each'),
  (17, 3, 13, 2, 'oz'),
  (18, 3, 9, 3, 'oz'),
  (19, 3, 4, 4, 'oz'),
  (20, 3, 14, 1, 'oz'),
  (21, 3, 7, 1, 'tbsp'),
  (22, 4, 15, 4, 'oz'),
  (23, 4, 16, 4, 'fl oz'),
  (24, 4, 14, 2, 'oz'),
  (25, 4, 17, 1, 'oz'),
  (26, 4, 6, 1, 'clove');

INSERT INTO "MenuItems" ("id", "recipeID", "price", "restaurantID") VALUES
  (101, 1, 19.50, 1),
  (102, 2, 16.00, 1),
  (103, 3, 23.00, 1),
  (104, 4, 20.00, 1),
  (201, 1, 20.00, 2),
  (202, 2, 16.50, 2),
  (203, 3, 23.50, 2),
  (204, 4, 20.50, 2),
  (301, 1, 18.50, 3),
  (302, 2, 15.50, 3),
  (303, 3, 22.50, 3),
  (304, 4, 19.50, 3);

INSERT INTO "Employees" ("id", "restaurantID", "name", "role") VALUES
  (1, 1, 'Sofia Moretti', 'Manager'),
  (2, 1, 'Luca Bellini', 'Chef'),
  (3, 2, 'Isabella Conti', 'Manager'),
  (4, 2, 'Marco Rinaldi', 'Chef'),
  (5, 3, 'Giulia Romano', 'Manager'),
  (6, 3, 'Matteo Greco', 'Chef');

-- A NULL customerName marks a dish that was made but wasted rather than sold.
INSERT INTO "DishesMade" ("id", "restaurantID", "menuItemID", "date", "customerName") VALUES
  (1, 1, 101, '2026-11-25', 'Ada Moretti'),
  (2, 1, 102, '2026-11-25', 'Rocco Bellini'),
  (3, 1, 103, '2026-11-26', NULL),
  (4, 1, 104, '2026-11-27', 'Lucia Conti'),
  (5, 2, 201, '2026-11-25', 'Nina Lombardi'),
  (6, 2, 202, '2026-11-26', NULL),
  (7, 2, 203, '2026-11-27', 'Luca Rossi'),
  (8, 2, 204, '2026-11-27', 'Sara Bianchi'),
  (9, 3, 301, '2026-11-25', 'Elena Marchetti'),
  (10, 3, 302, '2026-11-26', 'Paolo De Luca'),
  (11, 3, 303, '2026-11-27', NULL),
  (12, 3, 304, '2026-11-27', 'Mia Ferraro');

COMMIT;
