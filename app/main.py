import os
from contextlib import asynccontextmanager
from urllib.parse import urlparse

import httpx
import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

DATABASE_URL = os.environ.get('DATABASE_URL', '')
ACCOUNTS_ISSUER = os.environ.get('ACCOUNTS_ISSUER', 'https://atdev-accounts.cristopheriguaran-7.workers.dev').rstrip('/')
POOL = None

@asynccontextmanager
async def lifespan(app: FastAPI):
    global POOL
    if DATABASE_URL:
        POOL = ConnectionPool(DATABASE_URL, min_size=1, max_size=8, kwargs={'row_factory': dict_row}, open=True)
        with POOL.connection() as conn:
            conn.execute(open('schema.sql', encoding='utf-8').read())
    yield
    if POOL:
        POOL.close()

app = FastAPI(title='Amazing Search API', version='0.1.0', lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=os.getenv('ALLOWED_ORIGINS','*').split(','), allow_credentials=False, allow_methods=['GET'], allow_headers=['Authorization','Content-Type'])

@app.get('/healthz')
def healthz():
    if not POOL:
        return {'status':'degraded','database':'not_configured'}
    try:
        with POOL.connection() as conn:
            conn.execute('SELECT 1')
        return {'status':'ok','database':'ok'}
    except Exception:
        raise HTTPException(503, 'database_unavailable')

async def account_for(request: Request):
    token = request.headers.get('authorization','')
    if not token.lower().startswith('bearer '):
        raise HTTPException(401, 'authentication_required')
    async with httpx.AsyncClient(timeout=8) as client:
        try:
            response = await client.get(ACCOUNTS_ISSUER + '/oauth/userinfo', headers={'Authorization':token})
            response.raise_for_status()
            return response.json()
        except httpx.HTTPError:
            raise HTTPException(401, 'invalid_atdev_session')

@app.get('/api/config')
def public_config():
    return {'issuer': ACCOUNTS_ISSUER, 'client_id': os.getenv('OIDC_CLIENT_ID', ''), 'redirect_uri': os.getenv('OIDC_REDIRECT_URI', '')}

@app.get('/api/me')
async def me(request: Request):
    user = await account_for(request)
    return {'authenticated':True, 'user':{k:user.get(k) for k in ('sub','preferred_username','name','email') if user.get(k)}}

@app.get('/api/search')
def search(q: str = Query(min_length=1, max_length=200), page: int = Query(1, ge=1, le=100)):
    if not POOL:
        raise HTTPException(503, 'search_index_not_configured')
    offset = (page - 1) * 10
    with POOL.connection() as conn:
        rows = conn.execute("""SELECT url,title,description,ts_rank(search_vector, websearch_to_tsquery('simple', %s)) AS score
          FROM search_pages WHERE search_vector @@ websearch_to_tsquery('simple', %s)
          ORDER BY score DESC, fetched_at DESC LIMIT 10 OFFSET %s""", (q,q,offset)).fetchall()
    return {'query':q,'page':page,'results':rows}

@app.get('/api/stats')
def stats():
    if not POOL:
        return {'indexed_pages':0,'status':'database_not_configured'}
    with POOL.connection() as conn:
        row=conn.execute('SELECT count(*) AS indexed_pages FROM search_pages').fetchone()
    return row

app.mount('/', StaticFiles(directory='web', html=True), name='web')
