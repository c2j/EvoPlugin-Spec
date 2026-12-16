#!/bin/sh
# Launcher for the Java reference backend. Build first: mvn -q package
DIR="$(cd "$(dirname "$0")" && pwd)"
exec java -jar "$DIR/../target/evoplugin-java.jar" "$@"
