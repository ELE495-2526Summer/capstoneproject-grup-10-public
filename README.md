# TOBB ETU ELE495 - Capstone Project

# Autonomous Ping-Pong Basketball Robot

An autonomous robot that navigates a scaled basketball court, locates itself,
aims at a fixed basket, and launches ping-pong balls to score points — with no
human control during the run.


<!-- Replace the line below with a real photo of the finished robot -->
![Final Product](<img width="1126" height="2000" alt="WhatsApp Image 2026-07-24 at 22 50 12" src="https://github.com/user-attachments/assets/bf6460df-f402-4e73-a0e1-f88c3302c404" />)

**Demo video:** <!-- Paste your YouTube (unlisted) link here --> [Watch the demo](https://youtu.be/XXXXXXXXXXX)

## Table of Contents

- [Introduction](#introduction)
- [Features](#features)
  - [Hardware](#hardware)
  - [Operating System and Packages](#operating-system-and-packages)
  - [Applications](#applications)
- [How It Works](#how-it-works)
- [Installation](#installation)
- [Usage](#usage)
- [Project Structure](#project-structure)
- [Team](#team)
- [Course](#course)
- [Acknowledgements](#acknowledgements)

## Introduction

This project was developed for the ELE495 Capstone Project course at TOBB
University of Economics and Technology. The goal is a fully autonomous robot
that plays a simplified game of basketball with ping-pong balls on an
80 x 120 cm court.

The basket (15 cm inner diameter) is fixed to the right wall at a height of
25 cm. The court is divided into three regions along the long axis: a forbidden
zone, a 2-point zone, and a 3-point zone. Starting from a known position, the
robot estimates its own location, rotates to face the basket, computes the
required launch parameters, and fires the ball — all on its own. The passing
criterion is scoring at least 2 points within 5 minutes.

The system integrates embedded control, inertial and time-of-flight sensing,
a flywheel-based launcher, and a companion Android app that shows the robot's
live position over a WiFi socket.

## Features

- Autonomous self-localization using dead-reckoning
- Closed-loop heading control toward the basket (IMU feedback)
- Flywheel launcher with open-loop, voltage-compensated speed control
- Automatic aim-angle computation from the robot's estimated position
- Real-time position and status streaming to an Android app over TCP
- No manual control during a run

### Hardware

- Raspberry Pi 5 (main controller)
- Arduino Uno + WiFi (ESP8266) — basket subsystem
- BTS7960B motor drivers (flywheel motors & tank / drive motors)
- 2 x Force-Up 12V DC motors (flywheel), 45 degree launch angle
- BNO055 9-axis IMU (heading)
- VL53L0X time-of-flight distance sensor
- BEAM sensor (basket scoring detection)
- Power: 3S LiPo (11.1V) for motors, USB-C power bank for the Raspberry Pi,
  2S LiPo for the Arduino subsystem

### Operating System and Packages

- Raspberry Pi OS
- Python 3
- lgpio (GPIO control on the Raspberry Pi 5 / RP1)
- Adafruit CircuitPython: `adafruit_bno055`, `adafruit_vl53l0x` (Blinka)
- Android app: Kotlin

### Applications

- Main autonomous control software (Raspberry Pi, Python)
- Flywheel launcher control module
- Sensor and localization modules (IMU, ToF)
- Arduino firmware for the basket subsystem
- Android monitoring app (live position and status)

## How It Works

1. The robot starts from a known position and calibrates its sensors.
2. It estimates its position using dead-reckoning.
3. It rotates to the nearest grid alignment, then computes the exact aim angle
   toward the basket and turns to it using IMU feedback.
4. It measures its distance to the target and sets the flywheel speed
   accordingly, compensating for battery voltage.
5. The ball is fed into the spinning flywheels and launched toward the basket.
6. The Android app displays the robot's position and current state in real time.

## Installation

```bash
# On the Raspberry Pi 5
python3 -m venv venv
source venv/bin/activate
pip install lgpio adafruit-circuitpython-bno055 adafruit-circuitpython-vl53l0x
```

The Android app is built and installed from the `code/android_app` directory
using Android Studio.

## Usage

1. Power on the robot (motors, Raspberry Pi, and Arduino subsystems).
2. Place the robot at the defined starting position on the court.
3. Start the main control script on the Raspberry Pi:
   ```bash
   python3 code/main/main.py
   ```
4. (Optional) Open the Android app to monitor the robot's live position.
5. The robot runs autonomously until it scores or the time limit is reached.

## Project Structure

```
README.md
LICENSE

code/
  main/            # Main autonomous control software (Python)
  flywheel/        # Launcher speed control
  sensors/         # IMU and ToF modules
  arduino/         # Basket subsystem firmware
  android_app/     # Kotlin monitoring app

media/
  final_product.jpg
  ...              # Additional photos / screenshots

docs/
  Final_Paper.pdf
  Report1.pdf
  Report2.pdf
  Poster.pdf
```

## Team

- Betül Çapar
- Süleyman Efe Cansaran
- Yiğit Tengir
- Mehmet Çavuşoğlu

## Course

ELE495 - Capstone Project
TOBB University of Economics and Technology
Advisor: Dr. Ertan Kazıklı

## Acknowledgements

We thank our advisor Dr. Ertan Kazıklı and the ELE495 course staff for their
guidance throughout this project.
