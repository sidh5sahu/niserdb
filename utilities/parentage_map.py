from collections import defaultdict

class ParentageMap:
    def __init__(self):

        # parent -> child_type -> list[columns]
        self.parent_to_children = defaultdict(lambda: defaultdict(list))

        # child_type -> parent -> list[columns]
        self.child_to_parents = defaultdict(lambda: defaultdict(list))

    def add(self, parent, child_type, column):
        self.parent_to_children[parent][child_type].append(column)
        self.child_to_parents[child_type][parent].append(column)

    def get_children(self, parent):
        return list(self.parent_to_children.get(parent, {}).keys())

    def get_parents(self, child_type):
        return list(self.child_to_parents.get(child_type, {}).keys())

    def get_columns(self, parent, child_type):
        return self.parent_to_children.get(parent, {}).get(child_type, [])

# Example usage
parentage_map = ParentageMap()

# Add entries as parent, child
parentage_map.add("SensorGluingTable", "SensorTable", "top_sensor_id")
parentage_map.add("SensorGluingTable", "SensorTable", "bottom_sensor_id")
parentage_map.add("SensorGluingTable", "MainBridgeTable", "main_bridge_R_id")
parentage_map.add("SensorGluingTable", "MainBridgeTable", "main_bridge_L_id")
parentage_map.add("SensorGluingTable", "StumpBridgeTable", "stump_bridge_seh_id")
parentage_map.add("SensorGluingTable", "StumpBridgeTable", "stump_bridge_gb_id")
parentage_map.add("SensorGluingTable", "ModuleCarrierTable", "module_carrier_id")

parentage_map.add("SkeletonTable", "FEHTable", "feh_R_id")
parentage_map.add("SkeletonTable", "FEHTable", "feh_L_id")
parentage_map.add("SkeletonTable", "SEHTable", "seh_id")
parentage_map.add("SkeletonTable", "VTRxTable", "vtrx_id")
parentage_map.add("SkeletonTable", "GroundBalancerTable", "ground_balancer_id")

parentage_map.add("HybridGluingTable", "SensorGluingTable", "sensor_gluing_id")
parentage_map.add("HybridGluingTable", "SkeletonTable", "skeleton_id")
parentage_map.add("HybridGluingTable", "ModuleCarrierTable", "module_carrier_id")


if __name__ == "__main__":
    print(parentage_map.get_children("SkeletonTable"))
    print(parentage_map.get_parents("FEHTable"))
    print(parentage_map.get_columns("SkeletonTable", "FEHTable"))
