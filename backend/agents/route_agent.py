import math

from .gemini_client import MODEL_NAME, generate_reasoning


WAREHOUSES = [
    {"name": "tambaram", "lat": 12.9249, "lng": 80.1000},
    {"name": "guduvancheri", "lat": 12.8420, "lng": 80.0600},
    {"name": "chengalpattu", "lat": 12.6925, "lng": 79.9770},
]


def _euclidean(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    return math.sqrt((lat1 - lat2) ** 2 + (lng1 - lng2) ** 2)


def run_route_agent(user_lat: float, user_lng: float, warehouses: list | None = None) -> dict:
    wh_list = warehouses or WAREHOUSES
    nearest = min(
        wh_list,
        key=lambda warehouse: _euclidean(user_lat, user_lng, warehouse["lat"], warehouse["lng"]),
    )
    distance = round(_euclidean(user_lat, user_lng, nearest["lat"], nearest["lng"]), 4)
    reasoning = generate_reasoning(
        system_instruction=(
            f"You are a logistics routing agent using Google AI Studio model {MODEL_NAME}. "
            "Write a concise route explanation in 2 sentences maximum."
        ),
        user_prompt=(
            f"User latitude: {user_lat}\n"
            f"User longitude: {user_lng}\n"
            f"Warehouses: {wh_list}\n"
            f"Selected warehouse: {nearest['name']}\n"
            f"Distance score: {distance}\n"
            "Explain why this warehouse is the best route choice."
        ),
    )

    return {
        "selected_warehouse": nearest["name"],
        "distance": distance,
        "reasoning": reasoning,
        "warehouses": wh_list,
        "best_route": [[user_lat, user_lng], [nearest["lat"], nearest["lng"]]],
    }
