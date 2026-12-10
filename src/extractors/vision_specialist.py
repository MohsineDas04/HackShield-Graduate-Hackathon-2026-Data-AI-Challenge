import os
import re
from typing import List
from schemas.pydantic import EvidenceItem

def extract_vision_evidence(claim_data: dict) -> List[EvidenceItem]:
    """
    Implements the dual-path Vision Specialist. 
    Parses .svg fixtures via regex for fast testing, and routes .jpg/.png 
    to a VLM placeholder for real VehiDE images.
    """
    evidence = []
    attachments = claim_data.get("attachments", [])
    
    detected_zones = []
    
    for file_path in attachments:
        path_str = str(file_path).lower()
        filename = os.path.basename(path_str)
        
        # Path 1: SVG Fixtures (Fast offline testing)
        if path_str.endswith('.svg'):
            # Extract the zone directly from the fixture filename 
            # (e.g., "damage-left-side.svg" -> "left_side")
            match = re.search(r'damage-(.+?)\.svg', filename)
            if match:
                zone = match.group(1).replace('-', '_')
                detected_zones.append(zone)
            
        # Path 2: Real VehiDE Photos (VLM / Object Detection Placeholder)
        elif path_str.endswith(('.jpg', '.jpeg', '.png')):
            # TODO: Integrate LiteLLM vision inference for Day 3 VehiDE validation
            print(f"Warning: Real image {filename} detected. Routing to VLM pipeline (Not yet active).")
            # For now, we append a placeholder to trigger 'ambiguous' states
            detected_zones.append("vlm_pending")
            
    # Combine all detected zones into a single atomic EvidenceItem
    if detected_zones:
        # Deduplicate and sort for deterministic pytest behavior
        unique_zones = sorted(list(set(detected_zones)))
        
        evidence.append(EvidenceItem(
            id="ev-image-damage-zones",
            source_type="image",
            key="damaged_zones",
            value=unique_zones,  # e.g., ["front_bumper", "left_side", "rear_view"]
            raw_text_reference=f"Extracted from: {', '.join(detected_zones)}"
        ))
        
    return evidence