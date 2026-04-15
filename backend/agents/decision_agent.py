from .gemini_client import MODEL_NAME, generate_reasoning


def _compute_reward(stock: int, demand: int, distance: float) -> int:
    reward = 0
    reward += 55 if stock >= demand else -90

    if distance <= 0.08:
        reward += 30
    elif distance <= 0.18:
        reward += 15
    else:
        reward -= 10

    if demand >= 150:
        reward += 15
    elif demand <= 40:
        reward -= 5

    return reward


def _classify_decision(reward: int) -> str:
    if reward >= 60:
        return "accept"
    if reward >= 15:
        return "optimize"
    return "reject"


def run_decision_agent(stock: int, demand: int, distance: float) -> dict:
    reward = _compute_reward(stock, demand, distance)
    decision = _classify_decision(reward)
    reasoning = generate_reasoning(
        system_instruction=(
            f"You are a warehouse decision agent using Google AI Studio model {MODEL_NAME}. "
            "Write a concise professional explanation in 2 sentences maximum."
        ),
        user_prompt=(
            f"Available stock: {stock}\n"
            f"Predicted demand: {demand}\n"
            f"Distance score: {distance}\n"
            f"Reward score: {reward}\n"
            f"Decision label: {decision}\n"
            "Explain whether the request should be accepted, optimized, or rejected."
        ),
    )

    return {
        "reward": reward,
        "decision": decision,
        "reasoning": reasoning,
    }
