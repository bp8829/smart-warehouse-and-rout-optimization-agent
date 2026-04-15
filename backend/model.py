import pandas as pd
from sklearn.linear_model import LinearRegression

data = pd.read_csv("demand_data.csv")

models = {}

for product in data["product"].unique():

    df = data[data["product"] == product]

    X = df[["day"]]
    y = df["demand"]

    model = LinearRegression()
    model.fit(X, y)

    models[product] = model


# 🔥 FINAL DEMAND AGENT
def demand_agent(product, current_day, stock):

    import pandas as pd

    if product in models:
        pred = models[product].predict(
            pd.DataFrame([[current_day]], columns=["day"])
        )[0]
        return int(pred)

    # fallback
    if stock < 50:
        return stock + 50
    elif stock < 100:
        return stock + 30
    else:
        return stock