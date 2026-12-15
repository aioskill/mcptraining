from mcp.server.fastmcp import FastMCP

print()

mcp = FastMCP("MathAndWeatherServer", host="localhost", port=3002)


@mcp.tool()
def get_weather(city: str) -> str:
    """Fetches the current weather report for a specific city."""
    # In a real app, you would fetch from a weather API like OpenWeatherMap
    mock_weather_db = {
        "new york": "Sunny, 22°C (72°F)",
        "london": "Light rain, 15°C (59°F)",
        "tokyo": "Clear, 26°C (78°F)",
        "bengaluru": "Partly cloudy, 24°C (75°F)"
    }
    city_key = city.lower().strip()
    return mock_weather_db.get(city_key, f"Weather data unavailable for '{city}'.")

@mcp.resource("system://info")
def get_system_status() -> str:
    """Exposes system status as a readable resource context."""
    return "Status: Operational | Server Version: 1.0.0 | Uptime: 99.9%"


if __name__ == "__main__":
    # Start the server over SSE / HTTP
    # host="0.0.0.0" allows remote connections; use "127.0.0.1" for local-only.
    mcp.run(
        transport="sse"
    )
