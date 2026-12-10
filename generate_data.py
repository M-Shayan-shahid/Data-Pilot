import random
from datetime import date, timedelta
import pandas as pd

random.seed(42)

# product: (category, selling price, cost price)
PRODUCTS = {
    "Oud Perfume":   ("Perfume", 3000, 1800),
    "Rose Perfume":  ("Perfume", 2500, 1400),
    "Musk Perfume":  ("Perfume", 2000, 1100),
    "Amber Perfume": ("Perfume", 2800, 1600),
    "Gift Box":      ("Accessory", 800, 400),
    "Travel Spray":  ("Accessory", 600, 300),
}

rows = []
start = date(2026, 5, 1)

for day in range(180):
    d = start + timedelta(days=day)
    weekend_boost = 1.5 if d.weekday() >= 4 else 1.0   # Fri-Sun zyada sale
    growth = 1 + day / 360                              # halki upward trend

    for name, (category, price, cost) in PRODUCTS.items():
        base = 3 if category == "Perfume" else 2
        qty = int(random.randint(0, base) * weekend_boost * growth)
        if qty > 0:
            rows.append({
                "date": d.isoformat(),
                "product": name,
                "category": category,
                "quantity": qty,
                "unit_price": price,
                "unit_cost": cost,
            })

df = pd.DataFrame(rows)
df.to_csv("sales.csv", index=False)
print(f"sales.csv ban gayi: {len(df)} rows")
print(df.head())