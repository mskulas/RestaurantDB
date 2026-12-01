CREATE TABLE "Restaurants" (
  "id" int PRIMARY KEY,
  "location" varchar(50) NOT NULL
);

CREATE TABLE "Ingredients" (
  "id" int PRIMARY KEY,
  "name" varchar(50) NOT NULL
);

CREATE TABLE "Suppliers" (
  "id" int PRIMARY KEY,
  "name" varchar(50) NOT NULL,
  "location" varchar(50) NOT NULL
);

CREATE TABLE "Inventory" (
  "id" int PRIMARY KEY,
  "restaurantID" int NOT NULL,
  "ingredientID" int NOT NULL,
  "supplierID" int NOT NULL,
  "quantity" int NOT NULL,
  "unit" varchar(10) NOT NULL,
  "price" numeric(10,2) NOT NULL
);

CREATE TABLE "SupplierIngredients" (
  "supplierID" int NOT NULL REFERENCES "Suppliers" ("id"),
  "ingredientID" int NOT NULL REFERENCES "Ingredients" ("id"),
  "unit" varchar(10) NOT NULL,
  "price" numeric(10,2) NOT NULL,
  PRIMARY KEY ("supplierID", "ingredientID")
);

CREATE TABLE "LegacyInventoryPrices" (
  "inventoryID" int PRIMARY KEY,
  "restaurantID" int NOT NULL,
  "ingredientID" int NOT NULL,
  "supplierID" int NOT NULL,
  "unit" varchar(10) NOT NULL,
  "price" numeric(10,2) NOT NULL
);

CREATE TABLE "Recipes" (
  "id" int PRIMARY KEY,
  "name" varchar(50) NOT NULL
);

CREATE TABLE "IngredientUsage" (
  "id" int PRIMARY KEY,
  "recipeID" int NOT NULL,
  "ingredientID" int NOT NULL,
  "quantity" int NOT NULL,
  "unit" varchar(10) NOT NULL
);

CREATE TABLE "MenuItems" (
  "id" int PRIMARY KEY,
  "recipeID" int NOT NULL,
  "price" numeric(10,2) NOT NULL,
  "restaurantID" int NOT NULL
);

CREATE TABLE "Employees" (
  "id" int PRIMARY KEY,
  "restaurantID" int NOT NULL,
  "name" varchar(50) NOT NULL,
  "role" varchar(50) NOT NULL
);

CREATE TABLE "DishesMade" (
  "id" int PRIMARY KEY,
  "restaurantID" int NOT NULL,
  "menuItemID" int NOT NULL,
  "date" date NOT NULL,
  "customerName" varchar(50)
);

ALTER TABLE "Inventory" ADD FOREIGN KEY ("restaurantID") REFERENCES "Restaurants" ("id") DEFERRABLE INITIALLY IMMEDIATE;
ALTER TABLE "Inventory" ADD FOREIGN KEY ("ingredientID") REFERENCES "Ingredients" ("id") DEFERRABLE INITIALLY IMMEDIATE;
ALTER TABLE "Inventory" ADD FOREIGN KEY ("supplierID") REFERENCES "Suppliers" ("id") DEFERRABLE INITIALLY IMMEDIATE;
ALTER TABLE "IngredientUsage" ADD FOREIGN KEY ("recipeID") REFERENCES "Recipes" ("id") DEFERRABLE INITIALLY IMMEDIATE;
ALTER TABLE "IngredientUsage" ADD FOREIGN KEY ("ingredientID") REFERENCES "Ingredients" ("id") DEFERRABLE INITIALLY IMMEDIATE;
ALTER TABLE "MenuItems" ADD FOREIGN KEY ("recipeID") REFERENCES "Recipes" ("id") DEFERRABLE INITIALLY IMMEDIATE;
ALTER TABLE "MenuItems" ADD FOREIGN KEY ("restaurantID") REFERENCES "Restaurants" ("id") DEFERRABLE INITIALLY IMMEDIATE;
ALTER TABLE "Employees" ADD FOREIGN KEY ("restaurantID") REFERENCES "Restaurants" ("id") DEFERRABLE INITIALLY IMMEDIATE;
ALTER TABLE "DishesMade" ADD FOREIGN KEY ("restaurantID") REFERENCES "Restaurants" ("id") DEFERRABLE INITIALLY IMMEDIATE;
ALTER TABLE "DishesMade" ADD FOREIGN KEY ("menuItemID") REFERENCES "MenuItems" ("id") DEFERRABLE INITIALLY IMMEDIATE;
