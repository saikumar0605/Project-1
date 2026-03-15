import json
import logging
import json_repair

logger = logging.getLogger(__name__)

class JSONParser:
    """Parses and recovers broken JSON from LLM outputs."""
    
    @staticmethod
    def parse(response_text: str) -> dict:
        """Attempt to repair and parse JSON output from models."""
        try:
            return json.loads(response_text)
        except json.JSONDecodeError:
            pass
            
        # Extract from markdown block if wrapped
        if "```json" in response_text:
            try:
                block = response_text.split("```json")[-1].split("```")[0]
                return json.loads(block.strip())
            except (json.JSONDecodeError, ValueError):
                pass
                
        # Aggressive reconstruction using json-repair library
        logger.warning("Applying aggressive JSON repair algorithm...")
        try:
            repaired = json_repair.loads(response_text)
            if isinstance(repaired, dict):
                return repaired
            # If the repair parsed array but we want dict, failover.
            return repaired[0] if isinstance(repaired, list) and len(repaired) > 0 else {}
        except Exception as e:
            logger.error(f"Total JSON parsing failure across all 3 tiers: {str(e)}")
            return {}
