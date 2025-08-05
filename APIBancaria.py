# Reescrita estruturada e organizada com foco em boas práticas modernas

from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from fastapi.middleware.cors import CORSMiddleware
from jose import jwt, JWTError
from passlib.context import CryptContext
from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import datetime, timedelta
import uuid

# ========================
# Configuração da aplicação
# ========================
app = FastAPI(
    title="API Bancária Assíncrona",
    description="Gerenciamento de depósitos e saques com autenticação JWT"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ========================
# Configuração de segurança
# ========================
SECRET_KEY = "supersecretkey"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/token")

# ========================
# Banco de dados simulado
# ========================
fake_users_db = {
    "usuario": {
        "username": "usuario",
        "hashed_password": pwd_context.hash("senha"),
        "id": "user-123"
    }
}

transacoes_db = {}  # user_id -> List[Transacao]
saldos = {}          # user_id -> float

# ========================
# Modelos de dados
# ========================
class Token(BaseModel):
    access_token: str
    token_type: str

class TokenData(BaseModel):
    username: Optional[str] = None

class User(BaseModel):
    username: str
    id: str

class UserInDB(User):
    hashed_password: str

class Transacao(BaseModel):
    id: str
    tipo: str  # "deposito" ou "saque"
    valor: float
    timestamp: datetime

class TransacaoCreate(BaseModel):
    tipo: str = Field(..., regex="^(deposito|saque)$")
    valor: float = Field(..., gt=0)

# ========================
# Funções auxiliares
# ========================
def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)

def get_user(username: str) -> Optional[UserInDB]:
    user = fake_users_db.get(username)
    return UserInDB(**user) if user else None

def authenticate_user(username: str, password: str) -> Optional[UserInDB]:
    user = get_user(username)
    if user and verify_password(password, user.hashed_password):
        return user
    return None

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    expire = datetime.utcnow() + (expires_delta or timedelta(minutes=15))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

async def get_current_user(token: str = Depends(oauth2_scheme)) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Credenciais inválidas",
        headers={"WWW-Authenticate": "Bearer"}
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username = payload.get("sub")
        if not username:
            raise credentials_exception
    except JWTError:
        raise credentials_exception

    user = get_user(username)
    if not user:
        raise credentials_exception
    return user

# ========================
# Endpoints de autenticação
# ========================
@app.post("/token", response_model=Token)
async def login(form_data: OAuth2PasswordRequestForm = Depends()):
    user = authenticate_user(form_data.username, form_data.password)
    if not user:
        raise HTTPException(status_code=400, detail="Usuário ou senha inválidos")

    access_token = create_access_token(data={"sub": user.username})
    return {"access_token": access_token, "token_type": "bearer"}

# ========================
# Endpoints bancários
# ========================
@app.post("/transacoes", response_model=Transacao)
async def registrar_transacao(transacao: TransacaoCreate, user: User = Depends(get_current_user)):
    user_id = user.id

    if user_id not in transacoes_db:
        transacoes_db[user_id] = []
        saldos[user_id] = 0.0

    if transacao.tipo == "saque" and saldos[user_id] < transacao.valor:
        raise HTTPException(status_code=400, detail="Saldo insuficiente")

    nova_transacao = Transacao(
        id=str(uuid.uuid4()),
        tipo=transacao.tipo,
        valor=transacao.valor,
        timestamp=datetime.utcnow()
    )

    saldos[user_id] += transacao.valor if transacao.tipo == "deposito" else -transacao.valor
    transacoes_db[user_id].append(nova_transacao)
    return nova_transacao

@app.get("/extrato", response_model=List[Transacao])
async def obter_extrato(user: User = Depends(get_current_user)):
    return transacoes_db.get(user.id, [])

@app.get("/saldo")
async def obter_saldo(user: User = Depends(get_current_user)):
    return {"saldo": saldos.get(user.id, 0.0)}
