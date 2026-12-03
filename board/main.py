# Entry point after boot.py.
#
# This board is dedicated to the HarmonyOS agent, so there is no application
# loop here: the USB HID device was already brought up by boot.py, and the REPL
# stays free for `mpremote exec` commands issued by harmony_agent.board.
#
# If you want the board back for another project (for example the RGB light
# server this board shipped with), restore your backup with:
#     python tools/deploy.py --restore
print("harmony-agent: board ready")
