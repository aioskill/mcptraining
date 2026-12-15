import asyncio
from mcp import ClientSession
from mcp.client.sse import sse_client

async def run_client():
    async with sse_client("http://127.0.0.1:3002/sse") as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool(
                "get_weather",
                arguments={"city": "Tokyo"}
            )
            print("Tool Response:", result.content[0].text)

if __name__ == "__main__":
    asyncio.run(run_client())
