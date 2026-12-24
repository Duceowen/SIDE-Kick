"""
Side-Kick Public API

This module provides a safe, stable API for other EDMC plugins to access
Side-Kick data and functionality.

Usage from other plugins:
    try:
        import sidekick.api as sidekick_api
        
        # Check if API is available
        if sidekick_api.is_available():
            # Get current route information
            route_info = sidekick_api.get_route_info()
    except ImportError:
        # Side-Kick plugin not installed
        pass

API Version: Mirrors plugin version (version.json). Use get_version() at runtime.
Stability: Stable - Breaking changes will increment major version
"""

from typing import Dict, List, Optional, Any

from .log import logger


# Module-level reference to the Side-Kick instance
_instance = None

# API version: set at registration to match plugin version (version.json)
API_VERSION = "0.0.0"


def _get_instance():
    """
    Internal function to get the Side-Kick instance.
    
    Returns:
        Side-Kick instance or None if not initialized
    """
    return _instance


def register_instance(instance):
    """
    Register the Side-Kick instance for API access.
    
    This is called internally by load.py during plugin initialization.
    Other plugins should NOT call this function.
    
    Args:
        instance: The Side-Kick instance
    """
    global _instance, API_VERSION
    _instance = instance
    # Mirror main program version (version.json) so API version matches plugin release
    API_VERSION = str(getattr(instance, 'plugin_version', API_VERSION))
    logger.info(f"[Side-Kick API] Registered instance, API version {API_VERSION}")


def is_available() -> bool:
    """
    Check if the Side-Kick API is available.
    
    Returns:
        True if Side-Kick is loaded and API is ready, False otherwise
        
    Example:
        if sidekick_api.is_available():
            # Safe to use API
            pass
    """
    return _instance is not None


def get_version() -> str:
    """
    Get the API version (same as plugin version from version.json).
    
    Returns:
        API version string in semantic versioning format (e.g., "1.5.3")
    """
    return API_VERSION


def get_plugin_version() -> Optional[str]:
    """
    Get the Side-Kick plugin version.
    
    Returns:
        Plugin version string or None if not available
    """
    instance = _get_instance()
    if instance and hasattr(instance, 'plugin_version'):
        return instance.plugin_version
    return None


# =============================================================================
# ROUTE API
# =============================================================================

def get_route_info() -> Optional[Dict[str, Any]]:
    """
    Get current route information.
    
    Returns:
        Dictionary containing route information, or None if no route loaded:
        {
            'next_stop': str,              # Next waypoint system name
            'jumps_left': int,             # Estimated jumps remaining
            'offset': int,                 # Current position in route (0-based)
            'total_waypoints': int,        # Total number of waypoints
            'route_type': str,             # 'roadtoriches', 'fleetcarrier', 'neutron', or 'galaxy'
            'is_loaded': bool,             # True if route is loaded
            'distance_remaining': str,     # Distance remaining (formatted string)
            'fuel_remaining': float,       # Fuel remaining (if applicable)
            'fuel_used': float             # Fuel used so far (if applicable)
        }
        
    Example:
        route = sidekick_api.get_route_info()
        if route and route['is_loaded']:
            print(f"Next stop: {route['next_stop']}")
            print(f"Jumps left: {route['jumps_left']}")
    """
    instance = _get_instance()
    if not instance:
        return None

    route, waypoint = instance.route, instance.route.current
    return {
        'next_stop': waypoint.system if waypoint else "No route planned",
        'jumps_left': route.jumps_left,
        'offset': route.offset,
        'total_waypoints': len(route),
        'route_type': 'galaxy' if route.kind == 'generic' else route.kind,
        'is_loaded': bool(route),
        'distance_remaining': waypoint.data.get('distance remaining', '') if waypoint else '',
        'fuel_remaining': waypoint.data.get('fuel left', '') if waypoint else '',
        'fuel_used': waypoint.data.get('fuel used', '') if waypoint else '',
    }


def get_route_waypoints() -> Optional[List[str]]:
    """
    Get the rows of the current route. The first item of each row is the system name.
    
    Returns:
        List of rows (lists) or None if no route loaded.
        Returns a copy to prevent external modification.
        
    Example:
        waypoints = sidekick_api.get_route_waypoints()
        if waypoints:
            print(f"Route has {len(waypoints)} waypoints")
            print(f"First waypoint: {waypoints[0][0]}")
    """
    instance = _get_instance()
    return instance.route.legacy_rows() if instance and instance.route else None


def get_current_waypoint() -> Optional[str]:
    """
    Get the current/next waypoint system name.
    
    Returns:
        System name (string) or None if no route loaded
        
    Example:
        current = sidekick_api.get_current_waypoint()
        if current:
            print(f"Current waypoint: {current}")
    """
    instance = _get_instance()
    return instance.route.current.system if instance and instance.route else None


def get_route_progress() -> Optional[Dict[str, Any]]:
    """
    Get detailed route progress information.
    
    Returns:
        Dictionary with progress details or None if no route loaded:
        {
            'current_index': int,          # Current position (0-based)
            'total_waypoints': int,        # Total waypoints
            'percent_complete': float,     # Percentage complete (0-100)
            'waypoints_remaining': int,    # Waypoints left
            'current_waypoint': list,      # Current row, system name first
            'next_waypoint': list or None  # Next row (None if at end)
        }
        
    Example:
        progress = sidekick_api.get_route_progress()
        if progress:
            print(f"{progress['percent_complete']:.1f}% complete")
    """
    instance = _get_instance()
    if not instance or not instance.route:
        return None

    rows, offset, total = instance.route.legacy_rows(), instance.route.offset, len(instance.route)
    return {
        'current_index': offset,
        'total_waypoints': total,
        'percent_complete': offset / total * 100,
        'waypoints_remaining': total - offset,
        'current_waypoint': rows[offset],
        'next_waypoint': rows[offset + 1] if offset + 1 < total else None,
    }


# =============================================================================
# FLEET CARRIER API (removed)
# =============================================================================
# Carrier tracking is gone from Side-Kick. These stay so plugins that call them keep working.

def get_fleet_carriers() -> Optional[List[Dict[str, Any]]]:
    """Always None: Side-Kick no longer tracks fleet carriers."""
    return None


def get_fleet_carrier(callsign: str) -> Optional[Dict[str, Any]]:
    """Always None: Side-Kick no longer tracks fleet carriers."""
    return None


def get_selected_fleet_carrier() -> Optional[Dict[str, Any]]:
    """Always None: Side-Kick no longer tracks fleet carriers."""
    return None


def get_fleet_carrier_cargo(callsign: str) -> Optional[List[Dict[str, Any]]]:
    """Always None: Side-Kick no longer tracks fleet carriers."""
    return None


def get_fleet_carrier_ships(callsign: str) -> Optional[List[Dict[str, Any]]]:
    """Always None: Side-Kick no longer tracks fleet carriers."""
    return None


# =============================================================================
# PLAYER STATE API
# =============================================================================

def get_current_system() -> Optional[str]:
    """
    Get the player's current system name.
    
    Returns:
        System name (string) or None if not available
        
    Example:
        system = sidekick_api.get_current_system()
        if system:
            print(f"Current system: {system}")
    """
    instance = _get_instance()
    return instance.current_system if instance else None


def get_current_station() -> Optional[str]:
    """
    Get the player's current station name.
    
    Returns:
        Station name (string) or None if not docked
        
    Example:
        station = sidekick_api.get_current_station()
        if station:
            print(f"Docked at: {station}")
    """
    instance = _get_instance()
    return instance.current_station if instance else None


def is_docked() -> bool:
    """
    Check if the player is currently docked.
    
    Returns:
        True if docked, False otherwise
        
    Example:
        if sidekick_api.is_docked():
            print("Player is docked")
    """
    instance = _get_instance()
    return bool(instance and instance.current_station)


# =============================================================================
# UTILITY FUNCTIONS
# =============================================================================

def get_api_info() -> Dict[str, str]:
    """
    Get information about the Side-Kick API.
    
    Returns:
        Dictionary containing API metadata:
        {
            'api_version': str,            # API version
            'plugin_version': str,         # Plugin version
            'available': bool,             # Whether API is available
            'description': str             # API description
        }
        
    Example:
        info = sidekick_api.get_api_info()
        print(f"Side-Kick API v{info['api_version']}")
    """
    return {
        'api_version': API_VERSION,
        'plugin_version': get_plugin_version() or "Unknown",
        'available': is_available(),
        'description': 'Side-Kick Public API for EDMC plugins'
    }


# =============================================================================
# DEPRECATED / INTERNAL - DO NOT USE
# =============================================================================

def _get_raw_instance():
    """
    INTERNAL USE ONLY - Get raw Side-Kick instance.
    
    This function is for internal use only and may be removed in future versions.
    Other plugins should use the public API functions instead.
    
    Returns:
        Side-Kick instance or None
    """
    logger.warning("[Side-Kick API] _get_raw_instance() called - this is for internal use only")
    return _get_instance()
