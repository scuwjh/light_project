"""
Example: Configure per-rule models and temperatures

This example shows how to set different models and temperatures for different rules.
"""

from src.agent.config import RULE_MODEL_CONFIG

# Example 1: Different models for different complexity levels
RULE_MODEL_CONFIG.update({
    # Complex rules use GPT-4
    "empathy_evaluate": {
        "model": "openai/gpt-4",
        "temperature": 0.5
    },
    "explore_question": {
        "model": "openai/gpt-4",
        "temperature": 0.6
    },

    # Simple rules use GPT-3.5
    "star_sign": {
        "model": "openai/gpt-3.5-turbo",
        "temperature": 0.0
    },

    # Only adjust temperature, use default model
    "visual_image": {
        "temperature": 0.8  # Higher creativity for visual descriptions
    },

    # Other rules (rush_order, time_frame, etc.) use default config
})

# Example 2: Cost optimization
# Only critical rules use premium models
RULE_MODEL_CONFIG_COST_OPTIMIZED = {
    "rush_order": {
        "model": "openai/gpt-4",  # Critical business rule
        "temperature": 0.3
    },
    # All other rules use default (cheaper) model
}

# Example 3: Consistency vs Creativity
RULE_MODEL_CONFIG_BALANCED = {
    # Strict consistency for violation detection
    "perspective_confusion": {
        "temperature": 0.0
    },
    "name_hallucination": {
        "temperature": 0.0
    },

    # More creativity for quality analysis
    "visual_image": {
        "temperature": 0.8
    },
    "empathy_evaluate": {
        "temperature": 0.6
    },
}

if __name__ == "__main__":
    print("Per-Rule Model Configuration Examples")
    print("=" * 60)

    from src.agent.config import get_rule_model_config

    # Test the configuration
    test_rules = ["empathy_evaluate", "star_sign", "visual_image", "rush_order"]

    for rule in test_rules:
        config = get_rule_model_config(rule)
        if config:
            print(f"\n{rule}:")
            if "model" in config:
                print(f"  Model: {config['model']}")
            if "temperature" in config:
                print(f"  Temperature: {config['temperature']}")
        else:
            print(f"\n{rule}: Using default configuration")

    print("\n" + "=" * 60)
    print("Configuration loaded successfully!")
