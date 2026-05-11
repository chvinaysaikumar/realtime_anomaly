# features/feature_schema.py

from typing import List

class FeatureSchema:
    """
    Defines the schema of features for ML models
    """

    def __init__(self):
        # List all features used in training (exclude label and attack_cat)
        self.categorical_features: List[str] = ['proto', 'service', 'state']
        self.numeric_features: List[str] = [
            'dur', 'spkts', 'dpkts', 'sbytes', 'dbytes', 'rate', 'sload', 'dload',
            'sloss', 'dloss', 'sinpkt', 'dinpkt', 'sjit', 'djit', 'swin', 'dwin',
            'sttl', 'dttl', 'smeansz', 'dmeansz', 'trans_depth', 'response_body_len',
            'ct_src_dport_ltm', 'ct_dst_sport_ltm', 'is_ftp_login', 'ct_ftp_cmd',
            'ct_flw_http_mthd', 'is_sm_ips_ports'
        ]

    def get_all_features(self):
        return self.numeric_features + self.categorical_features
