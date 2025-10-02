import json
import socket, select
from threading import Thread, Lock, Event, current_thread

from QRCModels import *

import logging
logging.getLogger().setLevel(logging.DEBUG)


class QRCClient():
	def __init__(self, hostRef) -> None:
		self.socket			: socket.socket	= None
		self.settings		: QRCSettings	= None
		self.readbuf		: bytes			= None
		self.queue			: list			= []
		self.resonseHandlers: dict			= {}
		self.statusHandler	: any			= None #callable
		self.engine			: Engine		= None
		self.thread			:Thread			= None
		self.mutex			: Lock			= Lock()
		self.shutdown		: Event			= Event()
		self.connected		: Event			= Event()
		self.hostRef		: sp.BaseDevice = hostRef

	def __del__(self) -> None:
		self.disconnect()

	def connect(self, host:str= None, port:int= None, user:str= None, pw:str= None, settings:Optional[QRCSettings]= None):
		self.disconnect()
		with self.mutex:
			try:
				if settings:
					self.settings= settings
				else:
					self.settings= QRCSettings(host=host, port=int(port), username=user or None, password=pw or None)
				self.socket	= socket.socket(socket.AF_INET, socket.SOCK_STREAM)
				self.socket.settimeout(10)
				self.socket.connect((self.settings.host, self.settings.port))
				self.socket.setblocking(False)
				self.thread	= Thread(target= self._loop)
				self.shutdown.clear()
				self.thread.start()
				self._login(self.settings)
			except Exception as e:
				logging.info(e)

	def reconnect(self):
		if not self.connected.is_set() and self.settings != None:
			self.connect(settings=self.settings)

	def disconnect(self):
		self.shutdown.set()
		self.setStatus(DeviceStatus.Disconnect)

		with self.mutex:
			try:
				if self.thread:
					if self.thread is not current_thread():
						self.thread.join(30)
						if self.thread.is_alive():
							self.setStatus(DeviceStatus.DeviceError, "unable to shut down QRC socket thread")
							logging.fatal("unable to shut down QRC socket thread")

				if self.socket:
					try:
						self.socket.shutdown(socket.SHUT_RDWR)
					except:
						logging.info('failed to shutdown socket')
					try:
						self.socket.close()
					except:
						self.setStatus(DeviceStatus.DeviceError, "failed to close socket")
						logging.exception("failed to close socket")
			except:
				logging.exception("")
			finally:
				self.queue.clear()
				for id,callback in self.resonseHandlers.items():
					try:
						callback(None)
					except:
						pass
				self.resonseHandlers.clear()
				self.thread= None
				self.socket= None
				self.connected.clear()

	def send(self, job:JsonRPC, callback= None):
		logging.debug(f"send: {job}")
		if (job.id == 0 or job.id==None) and callback!=None:
			raise ValueError("Jobs with id==0 must not have a callback")
		with self.mutex:
			if not self.connected.is_set():
				raise RuntimeError("Unable to send request. Not Connected to Server.")
			if callback:
				self.resonseHandlers[job.id]= callback
			self.queue.append(job)

	def controlGet(self, params:str|list, callback= None):
		if isinstance(params, list):
			self.send(ControlGet(params=params), callback)
		elif isinstance(params, str):
			self.send(ControlGet(params=[params]), callback)
		else:
			raise TypeError()

	def controlSet(self, params:str|ParamValue, value:any= None, callback= None):
		if isinstance(params, ParamValue):
			self.send(ControlSet(params=params), callback)
		else:
			self.send(ControlSet(params=ParamValue(Name=params, Value=value)), callback)

	def setStatus(self, s:DeviceStatus, msg:str= None):
		if callable(self.statusHandler):
			self.statusHandler(msg or "", s.value)

	def setStatusHandler(self, callback):
		self.statusHandler= callback
		if self.connected.is_set():
			self.setStatus(DeviceStatus.Connected)
		else:
			self.setStatus(DeviceStatus.Disconnect)

	def _login(self, s:QRCSettings):
		if s.username and len(s.username)>0 and s.password and len(s.password)>0:
			if self.connected.wait(3):
				self.send(Login(params=User(User=s.username, Password=s.password)))

	def _read(self):
		with self.mutex:
			data= self.socket.recv(10*1024)
			if self.readbuf:
				data		= self.readbuf + data
				self.readbuf= None
			response	= data.split(b'\0')
			self.readbuf= response.pop()
		for r in response:
			self._handleResponse(r)

	def _write(self) -> bool:
		with self.mutex:
			if len(self.queue)>0:
				job:BaseModel= self.queue.pop(0)
		if job:
			data= job.model_dump_json(exclude_none=True).encode()+b'\0'
			self.socket.sendall(data)
			return True
		else:
			return False

	def _socketerror(self, e:Exception=None):
		if isinstance(e, ConnectionAbortedError):
			self.disconnect()
			self.setStatus(DeviceStatus.DeviceError, str(e))
			logging.error(str(e))
		else:
			self.disconnect()
			self.setStatus(DeviceStatus.DeviceError, str(e))
			logging.fatal(str(e))

	def _handleResponse(self, response):
		rdata= json.loads(response)
		if 'id' not in rdata and 'method' in rdata:
			if rdata['method'] == 'EngineStatus':
				try:
					e= EngineStatusResponse(**rdata)
				except Exception as e:
					logging.exception('')
				self.engine	= e.params
				self.connected.set()
				self.setStatus(DeviceStatus.Connected)
			else:
				logging.info(f"can not handle received package without id: {json.dumps(rdata)}")
		elif 'id' in rdata:
			id		= rdata['id']
			handler	= None
			with self.mutex:
				if id in self.resonseHandlers:
					handler= self.resonseHandlers[id]
					del self.resonseHandlers[id]
			if handler:
				try:
					handler(CommandResponse(**rdata))
				except:
					logging.exception(f"unable to parse response data: {rdata}")
					self.setStatus(DeviceStatus.DeviceError, "Invalid Data")
					handler(None)
			elif id == CommandId.NoResponse.value:
				pass # ignore
			elif id == CommandId.NoOp.value:
				pass # ignore ping/pong messages
			elif id == CommandId.Login.value:
				try:
					loginResult= CommandResponse(**rdata)
					if loginResult.error:
						self.setStatus(DeviceStatus.DeviceError, loginResult.error.message)
						logging.error(f"login failed: {loginResult.error}")
				except:
					logging.error(f"login failed: unable to parse response data: {rdata}")
					self.setStatus(DeviceStatus.DeviceError, "Login Failed")
			else:
				logging.debug(f'unhandled message: {json.dumps(rdata)}')
		else:
			logging.debug(f'unhandled message: {json.dumps(rdata)}')

	def _loop(self):
		keepalive= time.time()+self.settings.keepalive
		while True:
			try:
				handleRead	= [self.socket]
				handleWrite	= [self.socket] if len(self.queue)>0 else []
				handleError	= [self.socket]
				timeout		= 0 if len(self.resonseHandlers)>0 else  0.01
				r,w,e		= select.select(handleRead, handleWrite, handleError, timeout)

				if len(r)>0: # can read data from socket
					try:
						self._read()
					except Exception as ex:
						self._socketerror(ex)

				if len(w)>0: # can write data to socket
					try:
						if self._write():
							keepalive= time.time()+self.settings.keepalive
					except Exception as ex:
						self._socketerror(ex)

				if len(e)>0: # socket is in error state
					self._socketerror()

				if keepalive<time.time():
					logging.debug("send keepalive package")
					self.send(Nop())

			except ConnectionAbortedError as ex:
				self._socketerror(ex)

			finally:
				if self.shutdown.is_set():
					self.shutdown.clear()
					break
				time.sleep(0)

def test():
	client= QRCClient()
	print('try to connect..')
	client.connect('127.0.0.1', 1710)
	client.connected.wait(10)
	'''
	print('send ControlGet "all" (callback=print)')
	client.send(ControlGet(params=["CustomControlsToggle1", "CustomControlsToggle2", "CustomControlsTrigger1", "CustomControlsTrigger2"]), print)
	time.sleep(1)

	print('send ControlSet Trigger1 to 1')
	client.send(ControlSet(params=ParamValue(Name="CustomControlsTrigger1", Value=1)))
	time.sleep(5)

	print('send ControlSet Trigger1 to 1 print response (callback=print)')
	client.send(ControlSet(params=ParamValue(Name="CustomControlsTrigger1", Value=1)), print)
	time.sleep(5)
	'''
	print('use ::controlGet and ::controlSet')
	client.controlSet("CustomControlsTrigger1", True, print)
	time.sleep(1)

	#client.controlGet("Trigger1", print)
	#time.sleep(5)

	print('CTL+C to close the connection')
	try:
		while True:
			time.sleep(60)
			client.controlGet("Trigger1", print)
	except KeyboardInterrupt:
		print('try to close connection..')
		client.disconnect()
		print('..done')

if __name__ == "__main__":
	test()