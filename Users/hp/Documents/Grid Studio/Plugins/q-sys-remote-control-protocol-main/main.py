import sp,os,sys
sys.path.append(os.path.join(os.path.dirname(__file__), 'lib'))

import xml.etree.ElementTree as XML

from QRCClient import QRCClient
from QRCModels import CommandResponse, ParamValue, Error

import logging

class QRCDevice(sp.BaseDevice):
	pluginInfo = {
		"name" 			: "Q-SYS Remote Control Protocol",
		"category" 		: "Plugins",
		"description" 	: "System to control various functions within Q-SYS\r ",
		"author" 		: "SP",
		"version" 		: (1, 0, 1),
		"spVersion" 	: (1, 2, 0),
		"helpPath" 		: os.path.join(os.path.dirname(os.path.abspath(__file__)),"help.md"),
		"iconPath" 		: os.path.join(os.path.dirname(os.path.abspath(__file__)),"qsys.svg")
	}

	def __init__(self) -> None:
		super().__init__()
		self.client= QRCClient(self)

	def send(self, callback, name:str, value:any) -> None:
		def cb(data:CommandResponse):
			if data and data.error:
				callback({'error':data.error.dict()})
			elif not data:
				callback({'error':Error(code=-1, message="unknown error").dict()})
			else:
				callback(None)
		self.client.controlSet(name, value, cb)

	def receive(self, callback, name:str) -> None:
		def cb(data:CommandResponse):
			if data and data.error:
				callback({'error':data.error.dict()})
			elif not data or len(data.result)==0:
				callback({'error':Error(code=-1, message="unknown error").dict()})
			else:
				callback(data.result[0])
		self.client.controlGet(name, cb)

	def sendTrigger(self, callback, name:str) -> None:
		self.send(callback, name, 1)

	def sendInt(self, callback, name:str, value:int) -> None:
		self.send(callback, name, int(value))

	def loadControlsXml(self, path:str):
		controls= []
		p=path
		if not os.path.exists(p):
			p= os.path.join(os.getcwd(), path)
			if not os.path.exists(p):
				p= os.path.expanduser(os.path.join('~/',path))
				if not os.path.exists(p):
					p= os.path.join(os.path.join(os.path.join(os.environ['USERPROFILE']), 'Documents'), path)
					if not os.path.exists(p):
						logging.warning(f"failed to locate file: {path}")
						return controls
		try:
			xmlData= XML.parse(p)
			for control in xmlData.find('ExternalControls').findall('Control'):
				try:
					id	= control.attrib['Id']
					name= control.attrib['ControlName']
					type= control.attrib['Type']
					mode= control.attrib['Mode']
					controls.append({'id':id, 'name':name, 'type':type, 'mode':mode})
				except:
					logging.exception("unable to parse xml control")
		except:
			logging.exception(f"failed to parse file: {path}")
		for c in controls:
			id= c['id']
			self.controlsData.setTreeValue(f'{id}/Id', id)
			self.controlsData.setTreeValue(f'{id}/ControlName',	c['name'])
			self.controlsData.setTreeValue(f'{id}/Type',		c['type'])
			self.controlsData.setTreeValue(f'{id}/Mode',		c['mode'])
		return controls

	def afterInit(self):
		settings		= self.addContainer("Settings")
		self.ip			= settings.addStringParameter("IP", "")
		self.port		= settings.addIntParameter("Port", 1710 , 1, 65535)
		self.username	= settings.addStringParameter("Username", "")
		self.password	= settings.addStringParameter("Password", "")

		self.controlsXml	= self.objectContainer.addFileParameter("Load External Controls", "External Controls.xml", "*.xml")
		self.controlsData	= self.objectContainer.addDataParameter("Controls")

		sendTriggerAction = self.addAction("Send Trigger", "sendTrigger", self.sendTrigger)
		sendTriggerAction.addStringParameter("Control ID", "")

		sendBooleanAction = self.addAction("Send Boolean", "sendBoolean", self.send)
		sendBooleanAction.addStringParameter("Control ID", "")
		sendBooleanAction.addBoolParameter("Value", True)

		sendIntegerAction = self.addAction("Send Integer", "sendInteger", self.sendInt)
		sendIntegerAction.addStringParameter("Control ID", "")
		sendIntegerAction.addIntParameter("Value", 0)

		sendFloatAction = self.addAction("Send Float", "sendFloat", self.send)
		sendFloatAction.addStringParameter("Control ID", "")
		sendFloatAction.addFloatParameter("Value", 0.0)

		sendStringAction = self.addAction("Send String", "sendString", self.send)
		sendStringAction.addStringParameter("Control ID", "")
		sendStringAction.addStringParameter("Value", '')

		receiveAction = self.addAction("Get Control Data", "receiveControlData", self.receive)
		receiveAction.addStringParameter("Control ID", "")

		self.client.setStatusHandler(self.setStatus)
		self.addTimer('reconnect', 10, self.client.reconnect)

	def onParameterFeedback(self, parameter):
		if(
				parameter == self.ip
			or 	parameter == self.port
			or	parameter == self.username
			or	parameter == self.password
		):
			try:
				self.client.connect(self.ip.value, self.port.value, self.username.value, self.password.value)
			except:
				pass
		elif parameter.parent.name == 'User Parameter':
			self.client.controlSet(parameter.name, parameter.value)
		elif parameter == self.controlsXml:
			self.loadControlsXml(parameter.value)

	def shutdown(self):
		self.client.disconnect()

if __name__ == "__main__":
	sp.registerPlugin(QRCDevice)