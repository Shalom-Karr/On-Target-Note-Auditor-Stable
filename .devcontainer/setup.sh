#!/bin/bash
# Install system dependencies needed for Chrome and GUI extensions
sudo apt-get update && sudo apt-get install -y \
    wget gnupg unzip xvfb dbus-x11 x11-xserver-utils xdg-utils \
    libxss1 libgbm1 libasound2 fonts-liberation libu2f-udev libvulkan1

# Add Google Chrome repository securely
wget -q -O - https://dl.google.com/linux/linux_signing_key.pub | sudo gpg --dearmor -yes -o /usr/share/keyrings/google-chrome.gpg
echo "deb [arch=amd64 signed-by=/usr/share/keyrings/google-chrome.gpg] http://dl.google.com/linux/chrome/deb/ stable main" | sudo tee /etc/apt/sources.list.d/google-chrome.list

# Install Google Chrome Stable
sudo apt-get update
sudo apt-get install -y google-chrome-stable

# Download and extract the CapSolver extension
wget https://github.com/capsolver/capsolver-browser-extension/releases/download/v1.14.3/capsolver-browser-extension-chrome-v1.14.3.zip -O capsolver.zip
mkdir -p capsolver_extension
unzip -o capsolver.zip -d capsolver_extension
rm capsolver.zip

# Install Python requirements
pip install -r requirements.txt

# Install Cloudflare Tunnel (cloudflared) for Linux
curl -L --output cloudflared.deb https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64.deb
sudo dpkg -i cloudflared.deb
rm cloudflared.deb
