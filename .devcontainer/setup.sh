#!/bin/bash
# Install system dependencies
sudo apt-get update && sudo apt-get install -y wget gnupg unzip xterm x11-apps dbus-x11 xvfb dbus-x11 x11-xserver-utils xdg-utils libxss1 libappindicator1 libindicator7 libgbm1 libasound2

# Add Google Chrome repository
wget -q -O - https://dl.google.com/linux/linux_signing_key.pub | sudo gpg --dearmor -o /usr/share/keyrings/google-chrome.gpg
echo "deb [arch=amd64 signed-by=/usr/share/keyrings/google-chrome.gpg] http://dl.google.com/linux/chrome/deb/ stable main" | sudo tee /etc/apt/sources.list.d/google-chrome.list

# Install Google Chrome
sudo apt-get update
sudo apt-get install -y google-chrome-stable

# Download and extract the CapSolver extension (always fetching latest from github or hardcoding version)
wget https://github.com/capsolver/capsolver-browser-extension/releases/download/v1.14.3/capsolver-browser-extension-chrome-v1.14.3.zip -O capsolver.zip
mkdir -p capsolver_extension
unzip -o capsolver.zip -d capsolver_extension
rm capsolver.zip

# Install Python requirements
pip install -r requirements.txt