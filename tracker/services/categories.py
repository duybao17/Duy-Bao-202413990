"""Vietnamese display names for the USDA food categories (pure Python).

The database keeps the original USDA category name (so data stays traceable);
only what the user sees is translated. This is a project translation.
"""

CATEGORY_VI = {
    'Baked Products': 'Bánh mì và bánh nướng',
    'Beef Products': 'Thịt bò',
    'Cereal Grains and Pasta': 'Ngũ cốc và mì ống',
    'Dairy and Egg Products': 'Sữa, bơ, phô mai và trứng',
    'Fats and Oils': 'Dầu và mỡ',
    'Finfish and Shellfish Products': 'Cá và hải sản',
    'Fruits and Fruit Juices': 'Trái cây',
    'Legumes and Legume Products': 'Đậu và chế phẩm từ đậu',
    'Nut and Seed Products': 'Hạt và hạt giống',
    'Pork Products': 'Thịt heo',
    'Poultry Products': 'Thịt gia cầm',
    'Soups, Sauces, and Gravies': 'Súp, nước sốt và nước chấm',
    'Spices and Herbs': 'Gia vị và rau thơm',
    'Sweets': 'Đồ ngọt',
    'Vegetables and Vegetable Products': 'Rau củ',
}


def category_vi(name: str) -> str:
    """Vietnamese name of a category, or the original name if there is no translation."""
    return CATEGORY_VI.get(name, name)
