from contextlib import asynccontextmanager
from functools import lru_cache

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse

from .workflow import TITLE, CHANNELS, open_store
from .runtime import Conflict, Missing


@lru_cache(maxsize=1)
def store():
    return open_store()


@asynccontextmanager
async def lifespan(application):
    store()
    yield


app = FastAPI(title=TITLE, lifespan=lifespan)


@app.exception_handler(Conflict)
async def conflict_response(request, error):
    return JSONResponse(status_code=409, content={'detail': str(error)})


@app.exception_handler(Missing)
async def missing_response(request, error):
    return JSONResponse(status_code=404, content={'detail': str(error)})


@app.exception_handler(ValueError)
async def validation_response(request, error):
    return JSONResponse(status_code=422, content={'detail': str(error)})


@app.exception_handler(KeyError)
async def field_response(request, error):
    return JSONResponse(status_code=422, content={'detail': f'missing field {error}'})


@app.get('/health')
def readiness():
    registry = store()
    return {'status': 'ready', 'channels': [name for name in CHANNELS if registry.history(name)]}


@app.post('/api/route-entry')
def decision(request: dict):
    return store().decide(request)


@app.post('/api/channels/{channel}/browse')
def browse(channel: str, options: dict):
    return store().browse(channel, options)


@app.post('/api/channels/{channel}/review')
def review(channel: str, envelope: dict):
    return store().review(channel, envelope)


@app.post('/api/channels/{channel}/publish')
def publish(channel: str, envelope: dict):
    return store().publish(channel, envelope)


@app.post('/api/channels/{channel}/rollback')
def rollback(channel: str, envelope: dict):
    return store().rollback(channel, envelope)


@app.get('/api/channels/{channel}/history')
def history(channel: str):
    return {'channel': channel, 'publications': store().history(channel)}


@app.get('/api/receipts/{identifier}')
def receipt(identifier: str):
    return store().receipt(identifier)
