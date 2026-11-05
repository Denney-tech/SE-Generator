# Google-AI-Generated-Plan: Lormar-Class Refinery Station Blueprint Analysis
**Reference Wiki Page:** [Lormar-class Refinery Station | Wookieepedia](https://starwars.fandom.com/wiki/Lormar-class_Refinery_Station "Lormar class Refinery Station star wars fandom")  
**Reference Image File:** [Lormar-class Station Conceptual Art](https://static.wikia.nocookie.net/starwars/images/1/1b/Lormar-class_Refinery_Station.jpg/revision/latest?cb=20070224205500 "Lormar class Refinery Station star wars fandom")  
**Target Build Grid:** Large Grid Station or Large Ship  
**Target Scale:** ~1:4 Compression (~500m / 200 Large Blocks in Length)  
**Primary Function:** Heavy Industrial Production & Self-Sustaining Civilian Colony  

---

## 📐 1. Master Grid & Volumetric Scale Constraints

*   **Total Axial Length (Height):** 200 Large Blocks (500 meters)
*   **Target Population Baseline:** 300 Permanent Civilian Residents
*   **Structural Materiality:** Internal skeleton and heavy stress bands utilize `Heavy Armor Blocks` for automated stress management. External paneling and interior bulkheads utilize `Light Armor Blocks` and `Interior Panels` to keep total grid PCU and mass optimal.
*   **Conveyor Architecture:** A continuous structural spine containing a minimum of four parallel, redundant lines of `Large Conveyor Tubes` running vertically from the topmost section down to the bottommost industrial core.

---

## 🏢 2. Macro-Structural Zonal Breakdown

### Zone 1: The Top Tower & Biosphere (Command & Life Support)
*   **Visual Elements:** Sharp vertical spire tapering into a wide disc platform, capped by a transparent dome.
*   **Functional Infrastructure:**
    *   **The Spire Apex:** 1x `Laser Antenna`, 1x Standard `Antenna`, and 1x `Beacon` placed at the absolute maximum elevation coordinate.
    *   **The Bridge Vault:** Sub-surface heavily armored deck housing Flight Seats, Remote Control Blocks, and `Programmable Blocks` running diagnostic scripts.
    *   **The Greenhouse Dome:** Constructed using `Glass Blocks` housing a dense matrix of `Oxygen Farms` to provide the station's supplemental food/algae and O2 metrics. Emits a soft green interior light profile.
    *   **Solar Array Wings:** Horizontal static fins mounting alternating rows of `Solar Panels` and external `Oxygen Farms` calibrated to the local stellar angle.

### Zone 2: The Upper Ring (The Civilian City)
*   **Visual Elements:** A wide, hollow circular ring structure connected to the Zone 3 neck via radial spokes. 
*   **Functional Infrastructure:**
    *   **The Residential Ring:** A 1-block high (2.5m) internal ceiling layout broken down mathematically to house the 300 non-hot-bunking permanent residents without breaking the available volume.
        *   **20x Executive Suites:** 2x3 block footprint. Positioned on the Outer Rim featuring `Window Blocks`. Includes private bed, desk, couch, and personal `Corner LCDs`.
        *   **40x Family Apartments:** 2x2 block footprint. Designed for multi-year contract families. Houses 1x `Bed` and 1x `Bunk Bed` tucked into an alcove.
        *   **40x Modular Labor Dorms:** 1x2 block footprint. Positioned on the Inner Rim. Houses 4x permanent non-hot-bunking beds (two sets of `Bunk Beds` facing each other) with 4x `Freight Lockers` at the base.
        *   **6x Communal Heads:** Decentralized, shared bathroom and shower modules spaced equidistantly around the inner circumference.
    *   **Commercial Arcade:** A wide inner promenade lined with automated `Vending Machines`, `Store Blocks`, and decorative counter spaces simulating restaurants and essential amenities.
    *   **Upper Docking Clamps:** 2x extendable docking configurations utilizing `Connectors` or `Magnetic Plates` connected directly to the civilian transit corridors for passenger offloading.

### Zone 3: The Mid-Neck (Power Grid & Structural Spine)
*   **Visual Elements:** Narrow vertical column acting as the core tether between the civilian and industrial halves of the station.
*   **Functional Infrastructure:**
    *   **The Power Backbone:** Core cluster housing a minimum of 4x `Large Nuclear Reactors` and a high-density vertical stack of `Batteries`.
    *   **Vertical Personnel Highway:** A ring of automated `Passage Blocks` or sequential `Ladders` enveloping the reactor core, shielded by a double-layer of `Heavy Armor Blocks` to serve as blast plating.

### Zone 4: The Lower Disk (The Logistics Hub & Vault)
*   **Visual Elements:** A massive, thick circular hull section featuring distinct recessed mechanical openings.
*   **Functional Infrastructure:**
    *   **Internal Hangar Bays:** Multiple pressurized landing zones utilizing automated `Hangar Doors` equipped with `Sensor Blocks` for small grid mining craft and utility drones.
    *   **Lower Docking Arms:** 4x heavily reinforced, rigid structural pylons extending outward from the hull. Each mounts a large grid `Connector` linked to high-piston configurations to safely dock massive, unrefined bulk freighters (e.g., Action VI equivalents).
    *   **The Cargo Vault:** The entire deep internal volume of this disc is filled with a grid array of `Large Cargo Containers`. 

### Zone 5: The Bottom Section (The Heavy Industry Core)
*   **Visual Elements:** Heavy, rugged, industrial vertical spindle with visible structural ribs and external radiator fins.
*   **Functional Infrastructure:**
    *   **The Industrial Plant:** Rows of `Industrial Refineries` stacked symmetrically. Every refinery must be fitted with 4x `Yield Modules` to maximize production.
    *   **Dedicated Engineering Power:** Independent block of auxiliary `Large Hydrogen Engines` or secondary nuclear reactors dedicated solely to meeting the massive power spikes of the refining grid.
    *   **Slag Sorting Logic:** A terminal line of `Conveyor Sorters` set to whitelist refined ingots (pushing them up into the Zone 4 Vault) while blacklisting Stone/Slag, pushing waste material downward into automated `Ejector` or `Connector` blocks to purge unwanted mass.

---

## 🤖 3. SE Generator Scripting & Logical Requirements

1.  **Conveyor Integrity:** Connectors (Zone 4) ➡️ Conveyor Sorters (Incoming Ore Only) ➡️ Large Cargo Containers (Zone 4 Vault) ➡️ Industrial Refineries (Zone 5 Input) ➡️ Conveyor Sorters (Ingots Only) ➡️ Large Cargo Containers (Zone 4 Vault).
2.  **Life Support Loop:** Oxygen Farms / O2 Generators (Zone 1) ➡️ `Oxygen Tanks` (Concealed in Zone 3/4) ➡️ `Air Vents` (Zone 1 Bridge, Zone 2 Ring Apartments, Zone 4 Hangars).
3.  **Hangar Automation:** `Sensor` detects Friendly Grid ➡️ Depressurize Hangar Air Vent ➡️ Open Hangar Doors. Sensor clears ➡️ Close Hangar Doors ➡️ Pressurize Hangar Air Vent.
4.  **Aesthetic Lighting:** Zone 2 Civilian Ring uses warm, yellow/white lighting profiles. Zone 5 Industrial Core uses harsh, low-radius orange/red hazard lighting profiles.
