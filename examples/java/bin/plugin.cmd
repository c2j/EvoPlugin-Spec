@echo off
rem Launcher for the Java reference backend on Windows. Build first: mvn -q package
rem In plugin.json set "command": "bin/plugin.cmd" on Windows.
java -jar "%~dp0..\target\evoplugin-java.jar" %*
