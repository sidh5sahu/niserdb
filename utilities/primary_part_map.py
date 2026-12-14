"""Mapping of workflow table names to their primary part identifier column.

Keys are ``__tablename__`` strings of the workflow tables (assembly and
QC step result tables) plus the inventory tables; values name the column
on that table that identifies the part the row is about, e.g.
``"SensorTable": "sensor_id"``. ``utilities/save_dict_to_db.py`` uses
this map (via ``primary_part_map.get``) when propagating consume/used
flags and lineage to related rows; a table mapped to ``""``
(``MaterialReceivingCommonTable``) is treated as having no primary part
column.
"""

primary_part_map = {
    "ModuleFinalTable": "module_name",
    "KaptonGluingTable": "sensor_id",
    "SensorHVTailBondingTable": "sensor_id",
    "SensorHVTailPullTestTable": "sensor_id",
    "SensorHVTailEncapsulationTable": "sensor_id",
    "HVTable": "sensor_id",
    "IVTable": "sensor_id",
    "SensorGluingTable": "module_id",
    "NeedleMetrologyTable": "sensor_gluing_id",
    "SkeletonTable": "skeleton_id",
    "SkeletonTestTable": "skeleton_id",
    "HybridGluingTable": "module_id",
    "PullTestTable": "hybrid_gluing_id",
    "WireBondingTable": "hybrid_gluing_id",
    "ModuleEncapsulationTable": "hybrid_gluing_id",
    "ModuleEncapsulationGlueHeightTestTable": "module_encapsulation_id",
    "NoiseTestGiphtTable": "hybrid_gluing_id",
    "ModuleAdditionalCommentTable": "sensor_gluing_id",
    "BurninTestTable": "hybrid_gluing_id",
    "MaterialReceivingCommonTable": "",
    "SensorTable": "sensor_id",
    "FEHTable": "feh_id",
    "SEHTable": "seh_id",
    "VTRxTable": "vtrx_id",
    "ModuleCarrierTable": "module_carrier_id",
    "GroundBalancerTable": "ground_balancer_id",
    "JigTable": "name",
    "MainBridgeTable": "main_bridge_id",
    "StumpBridgeTable": "stump_bridge_id",
    "KaptonStripsTable": "kapton_id",
    "GlueTable": "glue_batch_id",
    "BondWireTable": "spool_id",
    "WireBonderWedgeToolTable": "wedge_tool_id",
    "VSensorTable": "sensor_id",
    "VFEHTable": "feh_id",
    "VSEHTable": "seh_id",
    "VMainBridgeTable": "main_bridge_id",
    "VStumpBridgeTable": "stump_bridge_id",
    "StationTable": "station_name",
}
