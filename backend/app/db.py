"""Persistência SQLite via SQLAlchemy.

Guarda TUDO sobre uma rodada (frase original, cada agente/persona, cada
mensagem trocada), para que o backend possa exibir a trilha completa ao
usuário no final -- mesmo que os agentes, durante a execução, jamais
tenham tido acesso a esse histórico.
"""
from __future__ import annotations

import datetime as dt
import os

from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    create_engine,
)
from sqlalchemy.orm import DeclarativeBase, Session, relationship, sessionmaker

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
os.makedirs(DATA_DIR, exist_ok=True)
DB_PATH = os.path.join(DATA_DIR, "app.db")
DATABASE_URL = f"sqlite:///{DB_PATH}"

engine = create_engine(
    DATABASE_URL, connect_args={"check_same_thread": False}
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    pass


def _now() -> dt.datetime:
    return dt.datetime.utcnow()


class Round(Base):
    __tablename__ = "rounds"

    id = Column(Integer, primary_key=True, autoincrement=True)
    frase_original = Column(Text, nullable=False)
    frase_final = Column(Text, nullable=True)
    num_agentes = Column(Integer, nullable=False)
    nivel_distorcao = Column(String(32), nullable=False, default="neutro")
    status = Column(String(32), nullable=False, default="criada")
    criado_em = Column(DateTime, default=_now)

    agents = relationship(
        "Agent", back_populates="round", order_by="Agent.ordem",
        cascade="all, delete-orphan",
    )


class Agent(Base):
    __tablename__ = "agents"

    id = Column(Integer, primary_key=True, autoincrement=True)
    round_id = Column(Integer, ForeignKey("rounds.id"), nullable=False)
    ordem = Column(Integer, nullable=False)
    nome = Column(String(128), nullable=False)
    personalidade = Column(Text, nullable=False)
    avatar = Column(String(16), nullable=True)
    criado_em = Column(DateTime, default=_now)

    round = relationship("Round", back_populates="agents")
    messages = relationship(
        "Message", back_populates="agent", cascade="all, delete-orphan"
    )


class Message(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, autoincrement=True)
    agent_id = Column(Integer, ForeignKey("agents.id"), nullable=False)
    frase_recebida = Column(Text, nullable=False)
    frase_enviada = Column(Text, nullable=True)
    erro = Column(Text, nullable=True)
    criado_em = Column(DateTime, default=_now)

    agent = relationship("Agent", back_populates="messages")


def init_db() -> None:
    Base.metadata.create_all(bind=engine)


def get_session() -> Session:
    return SessionLocal()
