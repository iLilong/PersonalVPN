# Third-party components

Personal VPN's original source is MIT licensed. The Windows installer includes a Python runtime, Tcl/Tk runtime, and the PyInstaller bootloader and files needed to run the controller without a separate Python installation. Their own licenses—not the project's MIT license—apply. The build collects the installed Python and PyInstaller license notices under licenses/ and retains license files supplied by the Python distribution. Tcl/Tk license: https://www.tcl-lang.org/software/tcltk/license.html.

- Python: https://docs.python.org/3/license.html
- PyInstaller (GPL with special distribution exception): https://pyinstaller.org/en/stable/license.html
- Inno Setup compiler: https://jrsoftware.org/isinfo.php (used to create installer; installer engine under its own terms)
- Tcl/Tk license: https://www.tcl-lang.org/software/tcltk/license.html

The VPN engines are not redistributed by this installer and must be obtained from official upstream sources. WireGuard, SoftEther, and OpenVPN retain their upstream licenses. All VPN processing stays within these independently installed engines.

VPN Gate is an independent academic public relay service. Its CSV data is retrieved only at the user's request; the VPN Gate plug-in, service, and VPN engines are not bundled. Its service terms and logging policy apply independently (https://www.vpngate.net/en/about_abuse.aspx).
