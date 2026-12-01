from enum import Enum


class AgentStatus(str, Enum):
    ONLINE = "ONLINE"
    OFFLINE = "OFFLINE"


class DeviceStatus(str, Enum):
    IDLE = "IDLE"
    BUSY = "BUSY"
    OFFLINE = "OFFLINE"
    UNAUTHORIZED = "UNAUTHORIZED"


class EngineType(str, Enum):
    ADB_MONKEY = "adb_monkey"
    MAXIM = "maxim"
    FASTBOT = "fastbot"


class StopMode(str, Enum):
    DURATION = "duration"
    EVENTS = "events"
    BOTH = "both"


class TaskStatus(str, Enum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    PARTIAL_FAILED = "PARTIAL_FAILED"
    FAILED = "FAILED"
    STOPPED = "STOPPED"


class RunStatus(str, Enum):
    PENDING = "PENDING"
    DISPATCHING = "DISPATCHING"
    PREPARING = "PREPARING"
    RUNNING = "RUNNING"
    STOPPING = "STOPPING"
    COMPLETED = "COMPLETED"
    STOPPED = "STOPPED"
    FAILED = "FAILED"


class IssueType(str, Enum):
    CRASH = "CRASH"
    ANR = "ANR"
    NATIVE_CRASH = "NATIVE_CRASH"
