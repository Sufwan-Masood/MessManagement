# Q-Sys Remote Control Protocol

This plugin connects to a Q-Sys system via the Q-SYS Remote Control (QRC) protocol via a TCP/IP connection. The current implementation allows some basic actions like sending trigger, boolean, integer, float and string.

## Properties

| Name | Description |
| ----- | ----- |
| IP | The IP address of the Q-SYS QRC controller |
| Port | The port number of Q-SYS QRC controller. Default should be 1710 |
| Username | The username needed to connect to the Q-SYS controller |
| Password | The password needed to connect to the Q-SYS controller |

## Q-SYS Remote Control Protocol

| Name | Description |
| ----- | ----- |
| Load External Controls | Can load the control ID, control name, type, and mode from an external xml file |
| Controls | The data tree structure that holds the details about the controls from the external xml file |


## Actions

### sendTrigger / Send Trigger 

Send a trigger command to the a specific control ID
| Name | Description |
| ----- | ----- |
| Control ID | The control ID that needs to receive the trigger command |


### sendBoolean / Send Boolean

Send a boolean value to the a specific control ID
| Name | Description |
| ----- | ----- |
| Control ID | The control ID that needs to receive the trigger command |
| Value | The boolean value to be sent |


### sendInteger / Send Integer

Send an integer value to the a specific control ID
| Name | Description |
| ----- | ----- |
| Control ID | The control ID that needs to receive the trigger command |
| Value | The integer value to be sent |


### sendFloat / Send Float

Send a float value to the a specific control ID
| Name | Description |
| ----- | ----- |
| Control ID | The control ID that needs to receive the trigger command |
| Value | The float value to be sent |

### sendString / Send String

Send a string value to the a specific control ID
| Name | Description |
| ----- | ----- |
| Control ID | The control ID that needs to receive the trigger command |
| Value | The string value to be sent |

### receiveControlData / Get Control Data

Get the value of a specific control ID
| Name | Description |
| ----- | ----- |
| Control ID | The control ID that you like to receive the value for |
