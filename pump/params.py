"""All dimensions in mm. Edit here, then rerun build.py, verify.py and blender_scene.py."""
# --- screws ---
C = 28.0            # centre distance, power to idler
R = 19.0            # power rotor crest radius
RP = C / 2          # pitch radius = power root = idler crest
RI = C - R          # idler root radius
LEAD = 72.0
LR = 144.0          # rotor length
PLENUM = 15.0
LB = LR + 2 * PLENUM  # body length
# --- fits (tune these to your printer) ---
CREST_GAP = 0.20    # rotor crest to housing bore, radial
FLANK_OFF = 0.16    # per-rotor inward offset of flanks and roots
THIN = 0.06         # extra tangential thinning per flank, at pitch radius
BACKLASH = 0.30     # timing gears, total at pitch circle
D_BRG_POCKET = 22.15
D_LAND = 10.10      # rotor / gear bore that locates on the shaft
D_GLAND = 13.70     # shaft O-ring gland
D_DOWEL = 4.10
D_INSERT = 4.0      # M3 heat-set insert hole
# --- bought parts ---
D_SHAFT = 10.0
BRG_OD, BRG_W = 22.0, 6.0      # 6900-2RS
COL_OD, COL_W = 20.0, 10.0     # 10 mm shaft collar, DIN 705
SEAL_CS = 2.0
# --- end plate stack, from pump face outward ---
T_THROAT = 3.0
T_GLAND = 2.8
T_FOL = 2.5
T_PLATE = 15.0
Z_BRG = T_THROAT + T_GLAND + T_FOL      # bearing inner face
SPACER_L = T_PLATE - (Z_BRG + BRG_W) + 1.5
GROOVE_OFF, GROOVE_W, GROOVE_D = 4.2, 2.7, 1.55   # face O-ring 70x2
# --- fixings ---
RODS = [(22, 26), (-22, 26), (22, -26), (-22, -26), (52, 0), (-52, 0)]
D_ROD = 5.5
DOWELS = [(38, -21), (-38, -21)]
# --- ports ---
PORT_R = 7.0
INSERT_X = 14.75
Y_TOP = 33.0
HOSE_ID = 19.0
# --- timing gears ---
GZ, GM, GBETA, GPA, GW = 20, 1.4, 20.0, 20.0, 14.0
HUB_L, HUB_OD = 9.0, 24.0
GEAR_Z = 1.5 + COL_W + 0.5     # gear face, above plate outer face
GCOV_H = GEAR_Z + GW + HUB_L + 2 + 3
FCAP_H = 1.5 + COL_W + 2 + 3
