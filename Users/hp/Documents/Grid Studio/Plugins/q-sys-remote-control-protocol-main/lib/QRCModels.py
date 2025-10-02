import time

from threading	import Lock
from typing		import Optional, List, Any
from pydantic	import BaseModel, Field
from enum 		import Enum

_autoincrement= 100 # IDs below this are reserved for internal use; see CommandId
_incrementlock= Lock()
def nextId():
	global _autoincrement
	with _incrementlock:
		# Q-Sys doc says: The id field must be a number and you can use whatever value you want.
		# but.. it seems to be a signed int32. if the value exceeds maxint32 the id of responses
		# gets 'null' and the response can not be handled properly
		if _autoincrement > 2100000000:
			_autoincrement= 100
		else:
			_autoincrement+=1
	return _autoincrement

class CommandId(Enum):# internally used IDs for system messages
	NoResponse	= 0
	NoOp		= 1
	Login		= 2


class DeviceStatus(Enum):
	Undefined	= 0
	Active		= 1
	Connected 	= 2
	Disconnect 	= 3
	DeviceError	= 4
	Standby		= 7
	Disabled	= 8

class QRCSettings(BaseModel):
	host		: str			= Field(..., min_length=3)
	port		: int
	keepalive	: int			= 30
	username	: Optional[str] = Field(None, min_length=3)
	password	: Optional[str] = Field(None, min_length=3)

class Error(BaseModel):
	code	: int
	message	: str

class Status(BaseModel):
	Code	: int
	String	: str

class JsonRPC(BaseModel):
	jsonrpc	: str				= '2.0'
	id		: int				= Field(default_factory=lambda:nextId())
	error	: Optional[Error]	= None

class Engine(BaseModel):
	Platform	: str
	State		: str
	DesignName	: str
	DesignCode	: str
	IsRedundant	: bool
	IsEmulator	: bool
	Status		: Status

class EngineStatusResponse(BaseModel):
	method: str	= "EngineStatus"
	params: Engine

class User(BaseModel):
	User	: str
	Password: str

class Login(JsonRPC):
	id		: int	= CommandId.Login.value
	method	: str	= "Login"
	params	: User

class Nop(JsonRPC):
	id		: int	= CommandId.NoOp.value
	method	: str	= "NoOp"
	params	: dict	= {}

class Param(BaseModel):
	Name: str

class ParamValue(Param):
	Value			: Any
	String			: Optional[str]			= None
	Position		: Optional[str]			= None
	Choices			: Optional[List[Any]]	= None
	Color			: Optional[str]			= None
	Indeterminate	: Optional[bool]		= None
	Invisible		: Optional[bool]		= None
	Disabled		: Optional[bool]		= None
	Legend			: Optional[str]			= None
	CssClass		: Optional[str]			= None

class CommandResponse(JsonRPC):
	result:Optional[Any]= None

class ControlSet(JsonRPC):
	method: str= "Control.Set"
	params: ParamValue

class ControlSetResponse(CommandResponse):
	result:ParamValue

class ControlGet(JsonRPC):
	method: str= "Control.Get"
	params: List[str]

class ControlGetResponse(CommandResponse):
	result: List[ParamValue]