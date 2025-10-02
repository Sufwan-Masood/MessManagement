import sp
import asyncio
import threading
import hashlib
import os
import re
import json


class PJLinkMaster(sp.BaseDevice):
    """
    Master object that manages multiple PJLink projectors.
    Provides actions to control all projectors simultaneously.
    """

    pluginInfo = {
        "name": "PJLink Master Controller",
        "category": "Projector Control",
        "description": "Master controller for multiple PJLink projectors",
        "author": "Stage Precision",
        "keywords": "pjlink, projector, master, multi",
        "version": (2, 0),
        "spVersion": (1, 9, 0),
        "helpPath": os.path.join(os.path.dirname(os.path.abspath(__file__)), "help.md"),
        "iconPath": os.path.join(os.path.dirname(os.path.abspath(__file__)), "pj.svg")
    }

    def __init__(self):
        sp.BaseDevice.__init__(self)
        self.projectors = []

    def afterInit(self):
        self.setIsRelationParent()

        self.addProjectorTrigger = self.objectContainer.addTrigger("Add PJLink Projector")

        # Master control actions that affect all projectors
        self.powerAllAction = self.addAction("Power All", "Master Control", self.powerAllProjectors)
        self.powerAllAction.addEnumParameter("State", 0, "On;Off")

        self.inputAllAction = self.addAction("Input All", "Master Control", self.inputAllProjectors)
        self.inputAllAction.addEnumParameter("Input", 0, "RGB1;RGB2;RGB3;Video1;Video2;Digital1;Digital2;Storage1;Network1;Network2")

        self.muteAllAction = self.addAction("Mute All", "Master Control", self.muteAllProjectors)
        self.muteAllAction.addEnumParameter("Type", 0, "Video mute on;Video mute off;Audio mute on;Audio mute off;Video and audio mute on;Video and audio mute off")

        self.freezeAllAction = self.addAction("Freeze All", "Master Control", self.freezeAllProjectors)
        self.freezeAllAction.addBoolParameter("Freeze", False)

        self.showStatusArrow(True, True)

    def onParameterFeedback(self, parameter):
        if parameter == self.addProjectorTrigger:
            # Create a new projector child object
            projectorChild = sp.createItem("PJLinkProjector", self.cc)
            projectorChild.relationParent.relationParent.value = self.cc.getControlAddress()
            self.projectors.append(projectorChild)

    def onEnabling(self):
        self.setStatus(sp.StatusType.Connected)
        self.showStatusArrow(False, True)

        if not self.relationChildren:
            projectorChild = sp.createItem("PJLinkProjector", self.cc)
            projectorChild.relationParent.relationParent.value = self.cc.getControlAddress()
            self.projectors.append(projectorChild)

    def onDisabling(self):
        self.setStatus(sp.StatusType.Disabled)
        self.showStatusArrow(False, False)

    def shutdown(self):
        self.setStatus(sp.StatusType.Disconnect)
        self.showStatusArrow(False, False)

    def powerAllProjectors(self, callback, state):

        async def execute():
            tasks = []
            for child in self.relationChildren:
                if hasattr(child, 'powerControl'):
                    task = child.powerControl(callback, state)
                    tasks.append(task)
            self.pushStatusOutput()
            if tasks:
                await asyncio.gather(*tasks, return_exceptions=True)
            callback({})

        sp.run_asyncio_coroutine_threadsafe(execute())

    def inputAllProjectors(self, callback, input_type):
        async def execute():
            tasks = []
            for child in self.relationChildren:
                if hasattr(child, 'inputSwitchControl'):
                    task = child.inputSwitchControl(callback, input_type)
                    tasks.append(task)
            if tasks:
                await asyncio.gather(*tasks, return_exceptions=True)
            callback({})

        sp.run_asyncio_coroutine_threadsafe(execute())

    def muteAllProjectors(self, callback, mute_type):

        async def execute():
            tasks = []
            for child in self.relationChildren:
                if hasattr(child, 'muteControl'):
                    task = child.muteControl(callback, mute_type)
                    tasks.append(task)
            if tasks:
                await asyncio.gather(*tasks, return_exceptions=True)
            callback({})

        sp.run_asyncio_coroutine_threadsafe(execute())

    def freezeAllProjectors(self, callback, freeze_state):

        async def execute():
            tasks = []
            for child in self.relationChildren:
                if hasattr(child, 'freezeControl'):
                    task = child.freezeControl(callback, freeze_state)
                    tasks.append(task)
            if tasks:
                await asyncio.gather(*tasks, return_exceptions=True)
            callback({})

        sp.run_asyncio_coroutine_threadsafe(execute())


class PJLinkProjector(sp.BaseDevice):
    """
    Individual PJLink projector object.
    Represents a single projector with full control capabilities.
    """

    pluginInfo = {
        "name": "PJLink Projector",
        "category": "Projector Control",
        "description": "Individual PJLink projector controller",
        "author": "Stage Precision",
        "keywords": "pjlink, projector, individual",
        "version": (2, 0),
        "spVersion": (1, 9, 0),
        "helpPath": os.path.join(os.path.dirname(os.path.abspath(__file__)), "help.md"),
        "iconPath": os.path.join(os.path.dirname(os.path.abspath(__file__)), "pj.svg")
    }

    def __init__(self):
        sp.BaseDevice.__init__(self)
        self.reader = None
        self.writer = None
        self.connected = False
        self.auth_digest = ''
        self.loop = None
        self.background_loop = None

    def afterInit(self):
        self.setIsRelationChild(PJLinkMaster)

        # Projector identification
        self.projectorName = self.objectContainer.addStringParameter("Projector Name", "Projector")
        self.targetIP = self.objectContainer.addIPParameter("Target IP", False)
        self.targetPort = self.objectContainer.addIntParameter("Target Port", 4352, 1, 65535)
        self.password = self.objectContainer.addStringParameter("Password", "")

        # Status entities
        self.entities.getSubPath("Status", True).value = ""
        self.entities.getSubPath("Name", True).value = ""
        self.entities.getSubPath("Manufacturer", True).value = ""
        self.entities.getSubPath("Product", True).value = ""
        self.entities.getSubPath("Serial Number", True).value = ""
        self.entities.getSubPath("Power", True).value = ""
        self.entities.getSubPath("Input Selection", True).value = ""
        self.entities.getSubPath("Mute", True).value = ""
        self.entities.getSubPath("Freeze", True).value = ""
        self.entities.getSubPath("Lamp Hour", True).value = ""
        self.entities.getSubPath("Errors/Fan", True).value = ""
        self.entities.getSubPath("Errors/Lamp", True).value = ""
        self.entities.getSubPath("Errors/Temperature", True).value = ""
        self.entities.getSubPath("Errors/Cover", True).value = ""
        self.entities.getSubPath("Errors/Filter", True).value = ""
        self.entities.getSubPath("Errors/Other", True).value = ""
        self.entities.getSubPath("Input Resolution", True).value = ""
        self.entities.getSubPath("Recommended Resolution", True).value = ""
        self.entities.getSubPath("Filter Use time", True).value = ""
        self.entities.getSubPath("Lamp Replacement", True).value = ""
        self.entities.getSubPath("Filter Replacement", True).value = ""

        # Control actions
        power_action = self.addAction("Power", "Control", self.powerControl)
        power_action.addEnumParameter("State", 0, "On;Off")

        input_switch_action = self.addAction("Input Switch", "Control", self.inputSwitchControl)
        input_switch_action.addEnumParameter("Input", 0, "RGB1;RGB2;RGB3;Video1;Video2;Digital1;Digital2;Storage1;Network1;Network2")

        mute_action = self.addAction("Mute", "Control", self.muteControl)
        mute_action.addEnumParameter("Type", 0, "Video mute on;Video mute off;Audio mute on;Audio mute off;Video and audio mute on;Video and audio mute off")

        speaker_vol_action = self.addAction("Speaker Volume", "Control", self.speakerVolume)
        speaker_vol_action.addIntParameter("Volume", 50, 0, 100)

        mic_vol_action = self.addAction("Microphone Volume", "Control", self.microphoneVolume)
        mic_vol_action.addIntParameter("Volume", 50, 0, 100)

        freeze_action = self.addAction("Freeze", "Control", self.freezeControl)
        freeze_action.addBoolParameter("Freeze", False)

        self.showStatusArrow(True, True)
        self.startBackgroundLoop()

    def startBackgroundLoop(self):
        def run_loop():
            self.background_loop = asyncio.new_event_loop()
            self.loop = self.background_loop
            asyncio.set_event_loop(self.loop)
            self.loop.create_task(self.connectionMonitorLoop())
            self.loop.run_forever()

        threading.Thread(target=run_loop, daemon=True).start()

    async def connectionMonitorLoop(self):
        while True:
            try:
                if not self.connected:
                    await self.connect()
                if self.connected:
                    await self.pollStatus()
            except Exception as e:
                self.logError(f"Monitor loop error: {e}")
                self.connected = False
                self.setStatus(sp.StatusType.ConnectionError, f"Polling failed: {str(e)}")
            await asyncio.sleep(5)

    async def connect(self):
        if not self.targetIP.isValidIP():
            self.setStatus(sp.StatusType.InvalidSettings, "Invalid IP Address format for Target IP.")
            self.connected = False
            return False
        try:
            self.reader, self.writer = await asyncio.open_connection(self.targetIP.value, self.targetPort.value)
            greeting = (await asyncio.wait_for(self.reader.readuntil(b'\r'), timeout=10)).decode().strip()
            self.log(f"Greeting received: {greeting}")
            m = re.match(r'^PJLINK\s+([01])(?:\s+([0-9A-Fa-f]{8}))?$', greeting)
            if not m:
                if greeting == 'PJLINK ERRA':
                    raise Exception("Authentication failed - incorrect password")
                raise Exception(f"Invalid PJLink greeting: {greeting}")
            auth_flag = m.group(1)
            seed = m.group(2)
            if auth_flag == '0':
                self.auth_digest = ''
                self.log("No authentication required (PJLINK 0)")
            else:
                if not seed:
                    raise Exception("PJLINK 1 greeting missing random seed")
                if len(seed) != 8:
                    self.log(f"Warning: Random string length is {len(seed)}, expected 8")
                password = (self.password.value or "").strip()
                masked = '*' * len(password)
                self.log(f"Auth seed from greeting: '{seed}' ; password: '{masked}'")
                md5 = hashlib.md5()
                md5.update((seed + password).encode('utf-8'))
                self.auth_digest = md5.hexdigest().upper()
                self.log(f"Generated auth digest (uppercase): {self.auth_digest[:8]}...")
            self.connected = True
            self.pushStatusInput()

            self.setStatus(sp.StatusType.Connected, f"Connected to {self.projectorName.value}")
            return True
        except asyncio.TimeoutError:
            self.logError("Connection timeout - no greeting received")
            self.connected = False
            self.setStatus(sp.StatusType.ConnectionError, "Connection timeout")
            return False
        except Exception as e:
            self.logError(f"Connection failed: {e}")
            self.connected = False
            self.setStatus(sp.StatusType.ConnectionError, f"Connection failed: {str(e)}")
            return False

    async def sendCommand(self, cmd: str):
        if not self.connected:
            if not await self.connect():
                return None
        if self.auth_digest:
            full_cmd = f"{self.auth_digest}{cmd}\r"
        else:
            full_cmd = f"{cmd}\r"
        self.log(f"Sending full command: '{(self.auth_digest[:8] + '...' if self.auth_digest else '')}{cmd}'")
        self.pushStatusOutput()

        try:
            self.writer.write(full_cmd.encode('utf-8'))
            await self.writer.drain()
            response = (await asyncio.wait_for(self.reader.readuntil(b'\r'), timeout=10)).decode('utf-8').strip()
            self.log(f"Response received: '{response}'")
            self.pushStatusInput()

            if response == 'PJLINK ERRA':
                self.logError("Authentication failed - incorrect password")
                self.setStatus(sp.StatusType.ConnectionError, "Authentication failed - incorrect password")
                self.connected = False
                return None
            if response.startswith('%1') or response.startswith('%2'):
                try:
                    _resp_cmd, value = response.split('=', 1)
                    if value == 'OK':
                        return 'OK'
                    if value.startswith('ERR'):
                        error_codes = {
                            'ERR1': 'Undefined command',
                            'ERR2': 'Out of parameter',
                            'ERR3': 'Unavailable time',
                            'ERR4': 'Projector/Display failure'
                        }
                        self.logError(f"PJLink error for command {cmd}: {error_codes.get(value, value)}")
                        return None
                    return value
                except ValueError:
                    self.logError(f"Invalid response format: {response}")
                    return None
            self.logError(f"Unexpected response format: {response}")
            return None
        except asyncio.TimeoutError:
            self.logError(f"Command timeout for: {cmd}")
            self.connected = False
            self.setStatus(sp.StatusType.ConnectionError, "Command timeout")
            return None
        except UnicodeDecodeError as e:
            self.logError(f"Response decode error: {e}")
            self.connected = False
            self.setStatus(sp.StatusType.ConnectionError, "Response decode error")
            return None
        except Exception as e:
            self.logError(f"Send command failed: {e}")
            self.connected = False
            self.setStatus(sp.StatusType.ConnectionError, f"Command failed: {str(e)}")
            return None

    async def pollStatus(self):
        # Power
        power = await self.sendCommand('%1POWR ?')
        if power:

            status_map = {'0': 'Off', '1': 'On', '2': 'Cooling', '3': 'Warm-up'}
            power_status = status_map.get(power, power)
            self.entities.getSubPath("Power", True).value = power_status
            self.entities.getSubPath("Status", True).value = power_status
            if power == '1':
                self.setStatus(sp.StatusType.Active, f"{self.projectorName.value} powered on - {power_status}")

            else:
                self.setStatus(sp.StatusType.Standby, f"{self.projectorName.value} status - {power_status}")

        # Name / Info
        name = await self.sendCommand('%1NAME ?')
        if name:
            self.entities.getSubPath("Name", True).value = name

        manufacturer = await self.sendCommand('%1INF1 ?')
        if manufacturer:
            self.entities.getSubPath("Manufacturer", True).value = manufacturer

        product = await self.sendCommand('%1INF2 ?')
        if product:
            self.entities.getSubPath("Product", True).value = product

        serial = await self.sendCommand('%1INFO ?')
        self.entities.getSubPath("Serial Number", True).value = serial if serial else "N/A"

        # Input
        input_sel = await self.sendCommand('%1INPT ?')
        if input_sel:
            input_map = {
                '11': 'RGB1', '12': 'RGB2', '13': 'RGB3',
                '21': 'Video1', '22': 'Video2',
                '31': 'Digital1', '32': 'Digital2',
                '41': 'Storage1', '51': 'Network1', '52': 'Network2'
            }
            self.entities.getSubPath("Input Selection", True).value = input_map.get(input_sel, input_sel)

        # Mute
        mute = await self.sendCommand('%1AVMT ?')
        if mute:
            mute_map = {'11': 'Video mute on', '21': 'Audio mute on', '31': 'Video and audio mute on',
                        '30': 'Video and audio mute off'}
            self.entities.getSubPath("Mute", True).value = mute_map.get(mute, mute)

        # Class 2 (may return ERR3 if unsupported)
        freeze = await self.sendCommand('%2FREZ ?')
        self.entities.getSubPath("Freeze", True).value = (
            'On' if freeze == '1' else 'Off') if freeze and freeze != 'ERR3' else "N/A"

        lamp = await self.sendCommand('%1LAMP ?')
        if lamp:
            try:
                values = lamp.strip().replace(',', ' ').split()
                lamp_array = []
                for i in range(0, len(values), 2):
                    if i + 1 < len(values):
                        hours = int(values[i])
                        state_code = values[i + 1]
                        state = "On" if state_code == "1" else "Off"
                        lamp_array.append({"Hours": hours, "State": state})

                lamp_dict = {f"Lamp{i+1}": lamp for i, lamp in enumerate(lamp_array)}
                valuetree = sp.ValueTree().fromDict(lamp_dict, "Lamp Hour")
                subValutree = self.entities.getSubPath("Lamp Hour", True)
                subValutree.merge(valuetree, True)
                self.log(f"Parsed Lamp Hours: {lamp_dict}")
            except (ValueError, IndexError) as e:
                self.logError(f"Error parsing lamp data '{lamp}': {e}")
                valuetree = sp.ValueTree().fromDict({}, "Lamp Hour")
                subValutree = self.entities.getSubPath("Lamp Hour", True)
                subValutree.merge(valuetree, True)
        else:
            valuetree = sp.ValueTree().fromDict({}, "Lamp Hour")
            subValutree = self.entities.getSubPath("Lamp Hour", True)
            subValutree.merge(valuetree, True)

        erst = await self.sendCommand('%1ERST ?')
        if erst and len(erst) >= 6:
            error_map = {'0': 'No error', '1': 'Warning', '2': 'Error'}
            self.entities.getSubPath("Errors/Fan", True).value = error_map.get(erst[0], erst[0])
            self.entities.getSubPath("Errors/Lamp", True).value = error_map.get(erst[1], erst[1])
            self.entities.getSubPath("Errors/Temperature", True).value = error_map.get(erst[2], erst[2])
            self.entities.getSubPath("Errors/Cover", True).value = error_map.get(erst[3], erst[3])
            self.entities.getSubPath("Errors/Filter", True).value = error_map.get(erst[4], erst[4])
            self.entities.getSubPath("Errors/Other", True).value = error_map.get(erst[5], erst[5])

        ires = await self.sendCommand('%2IRES ?')
        self.entities.getSubPath("Input Resolution", True).value = ires if ires and ires != 'ERR3' else "N/A"

        rres = await self.sendCommand('%2RRES ?')
        self.entities.getSubPath("Recommended Resolution", True).value = rres if rres and rres != 'ERR3' else "N/A"

        filt = await self.sendCommand('%2FILT ?')
        self.entities.getSubPath("Filter Use time", True).value = filt if filt and filt != 'ERR3' else "N/A"

        rlmp = await self.sendCommand('%2RLMP ?')
        self.entities.getSubPath("Lamp Replacement", True).value = rlmp if rlmp and rlmp != 'ERR3' else "N/A"

        rfil = await self.sendCommand('%2RFIL ?')
        self.entities.getSubPath("Filter Replacement", True).value = rfil if rfil and rfil != 'ERR3' else "N/A"

    def powerControl(self, callback, state):
        def task():
            async def inner():
                cmd = '%1POWR 1' if state == 0 else '%1POWR 0'  # 0: On, 1: Off
                resp = await self.sendCommand(cmd)
                success = resp == 'OK'
                if success:
                    await self.pollStatus()
                self.pushStatusOutput()
                self.loop.call_soon_threadsafe(callback, success)

            asyncio.ensure_future(inner(), loop=self.loop)

        self.loop.call_soon_threadsafe(task)

    def inputSwitchControl(self, callback, input_type):
        def task():
            async def inner():
                input_codes = ['11', '12', '13', '21', '22', '31', '32', '41', '51', '52']
                try:
                    code = input_codes[input_type] if input_type < len(input_codes) else '11'
                    resp = await self.sendCommand(f'%1INPT {code}')
                    success = resp == 'OK'
                    if success:
                        await self.pollStatus()
                    self.pushStatusOutput()

                    self.loop.call_soon_threadsafe(callback, success)
                except Exception as e:
                    self.logError(f"Input switch error: {e}")
                    self.loop.call_soon_threadsafe(callback, False)

            asyncio.ensure_future(inner(), loop=self.loop)

        self.loop.call_soon_threadsafe(task)

    def muteControl(self, callback, mute_type):
        def task():
            async def inner():
                self.log(f"Setting mute type: {mute_type}")
                # PJLink mute codes for all 6 states:
                # 0: Video mute on (11), 1: Video mute off (10), 2: Audio mute on (21),
                # 3: Audio mute off (20), 4: Video and audio mute on (31), 5: Video and audio mute off (30)
                codes = ['11', '10', '21', '20', '31', '30']
                try:
                    if mute_type < len(codes):
                        code = codes[mute_type]
                        resp = await self.sendCommand(f'%1AVMT {code}')
                        success = resp == 'OK'
                        if success:
                            await self.pollStatus()

                        self.loop.call_soon_threadsafe(callback, success)
                    else:
                        self.logError(f"Invalid mute type: {mute_type}")
                        self.loop.call_soon_threadsafe(callback, False)
                    self.pushStatusOutput()
                except Exception as e:
                    self.logError(f"Mute control error: {e}")
                    self.loop.call_soon_threadsafe(callback, False)

            asyncio.ensure_future(inner(), loop=self.loop)

        self.loop.call_soon_threadsafe(task)

    def speakerVolume(self, callback, vol):
        def task():
            async def inner():
                direction = 1 if vol > 50 else 0
                resp = await self.sendCommand(f'%2SVOL {direction}')
                success = resp == 'OK'
                self.pushStatusOutput()
                self.loop.call_soon_threadsafe(callback, success)

            asyncio.ensure_future(inner(), loop=self.loop)

        self.loop.call_soon_threadsafe(task)

    def microphoneVolume(self, callback, vol):
        def task():
            async def inner():
                direction = 1 if vol > 50 else 0
                resp = await self.sendCommand(f'%2MVOL {direction}')
                success = resp == 'OK'
                self.pushStatusOutput()
                self.loop.call_soon_threadsafe(callback, success)

            asyncio.ensure_future(inner(), loop=self.loop)

        self.loop.call_soon_threadsafe(task)

    def freezeControl(self, callback, state):
        def task():
            async def inner():
                cmd = '%2FREZ 1' if state else '%2FREZ 0'
                resp = await self.sendCommand(cmd)
                success = resp == 'OK'
                if success:
                    await self.pollStatus()
                self.pushStatusOutput()
                self.loop.call_soon_threadsafe(callback, success)

            asyncio.ensure_future(inner(), loop=self.loop)

        self.loop.call_soon_threadsafe(task)

    def onEnabling(self):
        self.setStatus(sp.StatusType.Standby, f"{self.projectorName.value} enabled")
        self.showStatusArrow(False, True)

    def onDisabling(self):
        self.setStatus(sp.StatusType.Disabled, f"{self.projectorName.value} disabled")
        self.showStatusArrow(False, False)
        if self.writer:
            try:
                self.writer.close()
                asyncio.run_coroutine_threadsafe(self.writer.wait_closed(), self.loop)
            except Exception as e:
                self.logError(f"Error while closing socket: {e}")

    def shutdown(self):
        self.setStatus(sp.StatusType.Disconnect, f"{self.projectorName.value} stopped")
        self.showStatusArrow(False, False)
        if self.background_loop:
            self.background_loop.call_soon_threadsafe(self.background_loop.stop)

    def onParameterFeedback(self, param):
        if param in (self.targetIP, self.targetPort, self.password):
            self.connected = False
            if self.writer:
                try:
                    self.writer.close()
                    if self.loop:
                        asyncio.run_coroutine_threadsafe(self.writer.wait_closed(), self.loop)
                except Exception as e:
                    self.logError(f"Error closing connection: {e}")

    def run(self):
        return


if __name__ == "__main__":
    sp.registerPlugin(PJLinkMaster)
    sp.registerPlugin(PJLinkProjector)
