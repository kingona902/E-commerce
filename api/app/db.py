"""SQLite record store: scoped entities plus command/session constraints."""
import copy
import uuid
from datetime import datetime, timezone
from sqlalchemy import create_engine, String, Integer, JSON, UniqueConstraint, event, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

SCHEMA_VERSION = '2.0'

def uid(prefix):
    return f'{prefix}-{uuid.uuid4().hex[:16]}'

def now():
    return datetime.now(timezone.utc).isoformat()

class Base(DeclarativeBase):
    pass

class Record(Base):
    __tablename__ = 'records'
    pk: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[str] = mapped_column(String, index=True)
    kind: Mapped[str] = mapped_column(String, index=True)
    key: Mapped[str] = mapped_column(String)
    body: Mapped[dict] = mapped_column(JSON)
    __table_args__ = (UniqueConstraint('run_id', 'kind', 'key'),)

class State(Base):
    __tablename__ = 'state'
    key: Mapped[str] = mapped_column(String, primary_key=True)
    value: Mapped[dict] = mapped_column(JSON)

class Command(Base):
    __tablename__ = 'idempotency_requests'
    pk: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[str] = mapped_column(String)
    command: Mapped[str] = mapped_column(String)
    key: Mapped[str] = mapped_column(String)
    payload_hash: Mapped[str] = mapped_column(String)
    response: Mapped[dict] = mapped_column(JSON)
    __table_args__ = (UniqueConstraint('run_id', 'command', 'key'),)

class OperatorSession(Base):
    __tablename__ = 'operator_sessions'
    token: Mapped[str] = mapped_column(String, primary_key=True)
    csrf: Mapped[str] = mapped_column(String)
    actor_id: Mapped[str] = mapped_column(String)
    expires: Mapped[int] = mapped_column(Integer)

def connect(url):
    engine = create_engine(url, connect_args={'check_same_thread': False, 'timeout': 10})
    @event.listens_for(engine, 'connect')
    def configure(conn, _):
        conn.execute('PRAGMA foreign_keys=ON')
        conn.execute('PRAGMA journal_mode=WAL')
        conn.execute('PRAGMA busy_timeout=10000')
    Base.metadata.create_all(engine)
    return engine, sessionmaker(engine, expire_on_commit=False)

class Store:
    def __init__(self, session, run_id):
        self.session, self.run_id = session, run_id

    def rows(self, kind):
        return [copy.deepcopy(x.body) for x in self.session.scalars(select(Record).where(Record.run_id == self.run_id, Record.kind == kind).order_by(Record.pk))]

    def get(self, kind, key):
        row = self.session.scalar(select(Record).where(Record.run_id == self.run_id, Record.kind == kind, Record.key == key))
        return copy.deepcopy(row.body) if row else None

    def put(self, kind, body):
        body = copy.deepcopy(body)
        body.setdefault('run_id', self.run_id)
        row = self.session.scalar(select(Record).where(Record.run_id == self.run_id, Record.kind == kind, Record.key == body['id']))
        if row:
            row.body = body
        else:
            self.session.add(Record(run_id=self.run_id, kind=kind, key=body['id'], body=body))
        self.session.flush()
        return body

    def add(self, record_kind, **body):
        body.setdefault('id', uid(record_kind))
        return self.put(record_kind, body)

    def audit(self, action, entity_id, actor, before=None, after=None):
        return self.add('audit', action=action, entity_id=entity_id, actor_id=actor, before=before, after=after, created_at=now())

    def task(self, kind, status='success', mode='template', human_modified=False, eligible=True):
        return self.add('task', kind=kind, status=status, mode=mode, human_modified=human_modified, automation_eligible=eligible, created_at=now())
