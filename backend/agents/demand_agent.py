from model import demand_agent as ml_demand_agent
from .gemini_client import MODEL_NAME, generate_reasoning


def run_demand_agent(product: str, day: int, stock: int) -> dict:
    predicted_demand = ml_demand_agent(product, day, stock)
    gap = predicted_demand - stock
    reasoning = generate_reasoning(
        system_instruction=(
            f"You are a warehouse demand forecasting agent using Google AI Studio model {MODEL_NAME}. "
            "Write a concise professional explanation in 2 sentences maximum."
        ),
        user_prompt=(
            f"Product: {product}\n"
            f"Day: {day}\n"
            f"Current stock: {stock}\n"
            f"Predicted demand: {predicted_demand}\n"
            f"Demand gap: {gap}\n"
            "Explain the forecast and whether replenishment is needed."
        ),
    )

    return {
        "predicted_demand": predicted_demand,
        "reasoning": reasoning,
    }
