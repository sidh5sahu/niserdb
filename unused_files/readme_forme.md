# 📌 Database Schema and Workflow Documentation

## 🔹 Overview
This document describes the database schema and workflow for a Flask-based application using **SQLAlchemy** as the ORM. The system supports various functionalities, including **user management, material tracking, workflow handling, and visual inspection**.

---

## 📂 Database Schema

### 🏷️ User Management
- **`UserTable`**: Stores user details such as username and password.
- **`DateTimeTable`**: Maintains records of timestamps for different activities.

### 🏭 Station & Workflow Tracking
- **`StationTable`**: Represents different stations with names, locations, and associated workflows.
- **`MaterialReceivingCommonTable`**: Tracks received materials, including the sender and receiving date.
- **`JigTable`**: Contains information about jigs used in workflows.
- **`KaptonTapeTable`**: Tracks Kapton tape data.

### 🔬 Sensor & Component Management
- **`SensorTable`**: Stores sensor-related information.
- **`FEHTable`**: Maintains Front-End Hybrid (FEH) data.
- **`SEHTable`**: Stores Sensor End Hybrid (SEH) information.
- **`VTRxTable`**: Contains VTRx-related data.
- **`GroundBalancerTable`**: Represents ground balancers.

### 🛠 Testing & Inspection
- **`VSensorTable`**, **`VFEHTable`**, **`VSEHTable`**: Stores visual inspection results for sensors, FEH, and SEH.
- **`HVTable`**, **`IVTable`**: Maintains high voltage and current-voltage test results.
- **`NoiseTestPh2ACFTable`**, **`NoiseTestGIPHTTable`**: Stores noise test results for different modules.
- **`BurninTestTable`**: Contains data on burn-in tests.

### 🧩 Gluing & Assembly
- **`GlueTable`**: Tracks glue batches and expiry dates.
- **`KaptonGluingTable`**: Manages Kapton gluing processes.
- **`SensorGluingTable`**: Stores sensor gluing records.
- **`HybridGluingTable`**: Tracks hybrid gluing information.

### 🔗 Bridges & Wire Bonding
- **`MainBridgeTable`**, **`StumpBridgeTable`**: Stores data about main and stump bridges.
- **`WireBondingTable`**: Manages wire bonding activities, including correction factors and force values.

---

## 📑 Workflow Components
This workflow supports various operations, ensuring smooth tracking and management.

### 📦 Material Handling
- **Material Receiver**: Logs received materials and quantities.
- **Jig & Sensor Management**: Tracks jigs and sensor placement.

### 🔍 Inspection & Quality Check
- **Visual Inspection**: Inspects sensors, FEH, and SEH.
- **Needle Metrology**: Tracks precision needle movements.

### 🔬 Testing & Evaluation
- **HV & IV Testing**: Evaluates electrical properties of modules.
- **Noise & Burn-in Testing**: Ensures module reliability.

### 🏗 Assembly & Finalization
- **Kapton Gluing**: Binds Kapton tapes to components.
- **Sensor & Hybrid Gluing**: Ensures secure attachment of sensors.
- **Wire Bonding**: Connects components using precision bonding techniques.

---

## 🎯 Conclusion
This structured database enables **efficient tracking, processing, and management** of module assembly at NISER. It integrates inspection, testing, and workflow steps into a streamlined digital solution.

---

