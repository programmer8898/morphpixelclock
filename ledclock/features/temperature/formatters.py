"""Temperature formatting utilities."""


def format_temperature(temp_value: float, unit: str) -> str:
    """
    Format temperature with unit symbol.
    
    Args:
        temp_value: Temperature value
        unit: Temperature unit ("C" or "F")
        
    Returns:
        Formatted temperature string
    """
    unit_symbol = "°C" if unit == "C" else "°F"
    return f"{temp_value:.1f}{unit_symbol}"
