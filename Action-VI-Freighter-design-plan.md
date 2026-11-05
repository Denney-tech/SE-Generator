# Google-AI-Generated-Plan: Action VI Bulk Transport Blueprint Analysis
**Reference Wiki Page:** [Action VI Bulk Transport | Wookieepedia](https://starwars.fandom.com/wiki/Action_VI_bulk_transport "Action VI bulk transport star wars fandom")  
**Reference Variant (Wild Karrde):** [Action VI Modified Freighter](https://starwars.fandom.com/wiki/Action_VI_bulk_transport/Legends "Action VI bulk transport star wars fandom")  
**Target Build Grid:** Large Grid Ship  
**Target Scale:** ~1:1 Accurate Scale (~100m–110m / 40–44 Large Blocks in Length)  
**Primary Function:** Unarmed Medium Bulk Freighter / Ore & Supply Hauler  

---

## 📐 1. Master Grid & Volumetric Scale Constraints

*   **Total Axial Length:** 40–44 Large Blocks (100m – 110m)
*   **Target Population Baseline:** 20 Crew + 5 Passengers (Utilizing a 3-Watch Hot-Bunk Rotation for Enlisted Crew)
*   **Structural Materiality:** Built almost entirely out of `Light Armor Blocks` and `Interior Panels` to keep total weight low and thruster requirements efficient. Highly vulnerable if unescorted.
*   **Conveyor Architecture:** A low-profile horizontal backbone running beneath the upper spine corridor to connect the rear fuel tanks and engines to all cargo modules below.

---

## 🏢 2. Macro-Structural Zonal Breakdown

### Zone 1: The Upper Spine "Handle" (Habitation & Bridge)
*   **Visual Elements:** A distinct, long tubular spine structure running along the upper crest of the ship's sloped hull. 
*   **Functional Infrastructure:**
    *   **The Bow Bridge:** Located at the absolute forward tip of the spine. Houses the main pilot flight seats, navigation consoles, and basic sensor packages.
    *   **Officer Country (Corridor A):** 
        *   **1x Captain's Quarters:** 1x2 large block space containing a private `Bed`, `Desk`, and personal storage `Locker`.
        *   **1x Officer Shared Bunk:** 1x1 block space housing 1x `Bunk Bed` shared by the XO and Chief Engineer.
    *   **The Civilian Wards (Corridor B):**
        *   **The Hot-Bunk Ward:** A tight 2x3 large block footprint housing exactly 6 physical beds (using 2x `Bunk Beds` and 2x single `Beds` or equivalent panel layouts). This services the 17 enlisted crew under a strict 3-watch rotating cycle.
        *   **The Passenger Pods:** 1x3 large block corridor holding 5x `Cryo Pods` lined up flush against the hull to comfortably hold up to 5 non-working passengers.
    *   **The Hub (Corridor C):** A 1-block high communal `Mess Hall` and single `Head/Bathroom` unit located right before the aft engineering door.

### Zone 2: The Main Lower Hull (The Cargo Holds)
*   **Visual Elements:** A massive, flat, wedge-shaped or slab-sided lower fuselage running directly beneath the cockpit spine.
*   **Functional Infrastructure:**
    *   **Uniform Cargo Matrix:** Filled completely with a symmetrical grid of `Large Cargo Containers`. 
    *   **Conveyor Sorter Bypass:** Equipped with bidirectional `Conveyor Sorters` to allow the ship to dump its entire cargo inventory into a station dock (like the Lormar) rapidly, or draw fuels/materials symmetrically.

### Zone 3: The Aft Spindle (Propulsion & Power Plant)
*   **Visual Elements:** Four distinct heavy ion engine nozzles grouped at the stern of the vessel.
*   **Functional Infrastructure:**
    *   **The Engine Room:** Houses 1x `Large Nuclear Reactor` or an array of `Small Nuclear Reactors` alongside several `Hydrogen Tanks` and `Large Warfare Batteries`.
    *   **Thrust Array:** Four clusters of main `Ion Thrusters` (or `Hydrogen Thrusters` disguised within the engine nacelles) providing high forward acceleration but sluggish, low-responsiveness rotational maneuvering.
    *   **Hyperdrive Array:** At least 2x `Jump Drives` tucked inside the engineering core to simulate its Class 3.0 primary hyperdrive system.

---

## 🤖 3. SE Generator Scripting & Logical Requirements

1.  **Cargo Unloading Priority:** External Docking `Connector` (Zone 2) ➡️ Sorter (Set to Drain All / Outgoing) ⬅️ Large Cargo Containers.
2.  **Cramped Atmosphere Rule:** Life support routing is kept compact. Air vents must map exclusively to the 1-block-high Upper Spine grid zones to preserve precious O2 volume inside an otherwise mechanical hull.
3.  **Watch-Locker Pairing:** The generator should spawn exactly 4x `Freight Lockers` inside the Hot-Bunk ward entryway to visually communicate the personal item swap requirement of a hot-bunking rotation.
