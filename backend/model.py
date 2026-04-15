import csv
from pathlib import Path


DATA_PATH = Path(__file__).with_name("demand_data.csv")


def _fit_line(points):
    if not points:
        return 0.0, 0.0

    if len(points) == 1:
        day, demand = points[0]
        return 0.0, float(demand)

    xs = [day for day, _ in points]
    ys = [demand for _, demand in points]

    mean_x = sum(xs) / len(xs)
    mean_y = sum(ys) / len(ys)
    denominator = sum((x - mean_x) ** 2 for x in xs)

    if denominator == 0:
        return 0.0, mean_y

    slope = sum((x - mean_x) * (y - mean_y) for x, y in points) / denominator
    intercept = mean_y - slope * mean_x
    return slope, intercept


def _load_models():
    product_rows = {}
    with DATA_PATH.open(newline="", encoding="utf-8") as csv_file:
        for row in csv.DictReader(csv_file):
            product = row["product"].strip().lower()
            point = (int(row["day"]), int(row["demand"]))
            product_rows.setdefault(product, []).append(point)

    models = {}
    for product, points in product_rows.items():
        models[product] = _fit_line(points)
    return models


models = _load_models()


def demand_agent(product, current_day, stock):
    product_key = str(product).strip().lower()
    slope, intercept = models.get(product_key, (0.0, float(stock)))
    prediction = round((slope * int(current_day)) + intercept)

    if prediction <= 0:
        if stock < 50:
            prediction = stock + 50
        elif stock < 100:
            prediction = stock + 30
        else:
            prediction = stock

    return max(int(prediction), 0)
