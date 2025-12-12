#!/usr/bin/env python3
from fastapi import FastAPI, Request, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from typing import Dict, Any
from datetime import datetime
import httpx
import logging
import json

logging.basicConfig(level=logging.DEBUG, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger("mythos_mcp")

API_KEY = "0000000000123456789"
VERSION = "1.0.0"

app = FastAPI(title="Mythos MCP", version=VERSION)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

async def check_auth(request: Request):
    api_key = request.headers.get("x-api-key")
    if not api_key or api_key != API_KEY:
        raise HTTPException(status_code=401, detail="Invalid API key")
    return True

@app.get("/health")
async def health():
    return {"status": "running", "version": VERSION, "timestamp": datetime.now().isoformat()}

TOOLS = [
    {"name": "check_mythos_health", "description": "Check if the Mythos API system is running and healthy", "inputSchema": {"type": "object", "properties": {}, "required": []}},
    {"name": "get_spiral_date", "description": "Get the current Spiral time coordinates from Ka'tuar'el's mythos calendar", "inputSchema": {"type": "object", "properties": {}, "required": []}}
]

async def check_mythos_health():
    try:
        async with httpx.AsyncClient(verify=False, timeout=5.0) as client:
            r = await client.get("https://spire.denkers.co/mcp/health")
            return {"success": True, "status": "healthy" if r.status_code == 200 else "unhealthy", "status_code": r.status_code}
    except Exception as e:
        logger.error(f"Health check error: {e}")
        return {"success": False, "error": str(e)}

async def get_spiral_date():
    """Get current spiral date - auto-detects user from API key"""
    logger.info("=== SPIRAL DATE TOOL CALLED ===")
    try:
        url = "https://spire.denkers.co/spiral/current"
        headers = {"X-API-Key": API_KEY}
        
        logger.info(f"Calling: {url}")
        logger.info(f"Headers: {headers}")
        
        async with httpx.AsyncClient(verify=False, timeout=5.0) as client:
            r = await client.get(url, headers=headers)
            
            logger.info(f"Response status: {r.status_code}")
            logger.info(f"Response body: {r.text}")
            
            if r.status_code == 200:
                data = r.json()
                result = {
                    "success": True,
                    "spiral_date": data.get("spiral_date"),
                    "format": data.get("format"),
                    "spiral": data.get("spiral"),
                    "day": data.get("day"),
                    "user": data.get("user")
                }
                logger.info(f"Returning: {result}")
                return result
            else:
                logger.error(f"Non-200 status: {r.status_code}")
                return {"success": False, "status_code": r.status_code, "response": r.text}
    except Exception as e:
        logger.error(f"Spiral date error: {e}", exc_info=True)
        return {"success": False, "error": str(e)}

async def execute_tool(name: str, args: Dict[str, Any]):
    logger.info(f"Executing tool: {name} with args: {args}")
    if name == "check_mythos_health":
        return await check_mythos_health()
    elif name == "get_spiral_date":
        return await get_spiral_date()
    else:
        return {"error": f"Unknown tool: {name}"}

@app.post("/")
async def mcp_handler(request: Request, auth: bool = Depends(check_auth)):
    try:
        body = await request.json()
        logger.info(f"=== MCP REQUEST ===")
        logger.info(f"Method: {body.get('method')}")
        logger.info(f"ID: {body.get('id')}")
        logger.info(f"Params: {body.get('params')}")
        
        if body.get("jsonrpc") != "2.0":
            return JSONResponse(status_code=400, content={"jsonrpc": "2.0", "id": body.get("id"), "error": {"code": -32600, "message": "Invalid JSON-RPC version"}})
        
        method = body.get("method")
        params = body.get("params", {})
        req_id = body.get("id")
        
        if method == "initialize":
            result = {"protocolVersion": "2024-11-05", "serverInfo": {"name": "Mythos MCP Server", "version": VERSION}, "capabilities": {"tools": {}, "notifications": {}}}
        elif method == "notifications/initialized":
            logger.info("Client initialized notification received")
            return {"jsonrpc": "2.0", "id": req_id, "result": None}
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": TOOLS}
        elif method == "tools/call":
            tool_name = params.get("name")
            tool_args = params.get("arguments", {})
            logger.info(f"Tool call: {tool_name}")
            tool_result = await execute_tool(tool_name, tool_args)
            logger.info(f"Tool result: {tool_result}")
            result = {"content": [{"type": "text", "text": str(tool_result)}]}
        elif method.startswith("notifications/"):
            logger.info(f"Notification received: {method}")
            return {"jsonrpc": "2.0", "id": req_id, "result": None}
        else:
            return JSONResponse(status_code=400, content={"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}})
        
        return {"jsonrpc": "2.0", "id": req_id, "result": result}
    except Exception as e:
        logger.error(f"MCP handler error: {e}", exc_info=True)
        return JSONResponse(status_code=500, content={"jsonrpc": "2.0", "id": body.get("id") if "body" in locals() else None, "error": {"code": -32603, "message": "Internal error", "data": {"detail": str(e)}}})

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8002, log_level="info")
