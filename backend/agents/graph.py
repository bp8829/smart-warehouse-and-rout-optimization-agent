from typing import TypedDict

from .decision_agent import run_decision_agent
from .demand_agent import run_demand_agent
from .inventory_agent import run_inventory_agent
from .route_agent import run_route_agent


class WarehouseState(TypedDict):
    product: str
    day: int
    stock: int
    lat: float
    lng: float
    predicted_demand: int
    demand_reasoning: str
    new_stock: int
    inventory_reasoning: str
    selected_warehouse: str
    distance: float
    route_reasoning: str
    reward: int
    decision: str
    decision_reasoning: str


def run_agent_graph(product: str, day: int, stock: int, lat: float, lng: float) -> dict:
    demand_result = run_demand_agent(product, day, stock)
    restock_change = max(0, demand_result["predicted_demand"] - stock)
    inventory_result = run_inventory_agent(product, stock, restock_change, persist=False)
    route_result = run_route_agent(lat, lng)
    decision_result = run_decision_agent(
        stock=inventory_result["new_stock"],
        demand=demand_result["predicted_demand"],
        distance=route_result["distance"],
    )

    final: WarehouseState = {
        "product": product,
        "day": day,
        "stock": stock,
        "lat": lat,
        "lng": lng,
        "predicted_demand": demand_result["predicted_demand"],
        "demand_reasoning": demand_result["reasoning"],
        "new_stock": inventory_result["new_stock"],
        "inventory_reasoning": inventory_result["reasoning"],
        "selected_warehouse": route_result["selected_warehouse"],
        "distance": route_result["distance"],
        "route_reasoning": route_result["reasoning"],
        "reward": decision_result["reward"],
        "decision": decision_result["decision"],
        "decision_reasoning": decision_result["reasoning"],
    }

    return {
        "predicted_demand": final["predicted_demand"],
        "recommended_stock": final["new_stock"],
        "warehouse": final["selected_warehouse"],
        "distance": final["distance"],
        "reward": final["reward"],
        "decision": final["decision"],
        "reasoning": {
            "demand": final["demand_reasoning"],
            "inventory": final["inventory_reasoning"],
            "route": final["route_reasoning"],
            "decision": final["decision_reasoning"],
        },
    }
