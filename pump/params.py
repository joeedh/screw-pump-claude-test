"""Every dimension of the pump, in millimetres and degrees.

Edit here, then rerun build.py, verify.py and (optionally) blender_scene.py and export_web.py.
The values under "Fits" are the ones to tune to your own printer, using stl/fit_coupon.stl.

Coordinates used everywhere: z runs along the shafts, y is up and x is across the three screws.
z = 0 is the discharge (far) face of the body; the drive and the timing gears are at the +z end.
"""

# --- Screws -------------------------------------------------------------------------------
C = 28.0  # centre distance, power screw to idler
R = 19.0  # power screw crest radius
RP = C / 2  # pitch radius; also the power screw's root and the idler's crest
RI = C - R  # idler root radius
LEAD = 72.0  # axial advance per turn; long enough to keep flank overhang near 51 degrees
LR = 144.0  # screw length: 2 leads, against about 1.19 for one sealed chamber
PLENUM = 15.0  # open space past each end of the screws, where the ports enter
LB = LR + 2 * PLENUM  # body length

# --- Fits ---------------------------------------------------------------------------------
CREST_GAP = 0.20  # screw crest to housing bore, radial; the main leak path
FLANK_OFF = 0.16  # inward offset of each screw's flanks and roots
THIN = 0.06  # extra thinning of each thread flank, measured around the pitch circle
BACKLASH = 0.30  # timing gears, total at the pitch circle
D_BRG_POCKET = 22.15  # bearing pocket
D_LAND = 10.10  # bores that locate on the shaft (screws, gears, crank)
D_GLAND = 13.70  # shaft O-ring gland
D_DOWEL = 4.10  # dowel pin hole
D_INSERT = 4.0  # M3 heat-set insert hole

# --- Bought parts -------------------------------------------------------------------------
D_SHAFT = 10.0
BRG_OD, BRG_W = 22.0, 6.0  # 6900-2RS bearing, 10 mm bore
COL_OD, COL_W = 20.0, 10.0  # 10 mm shaft collar, DIN 705
SEAL_CS = 2.0  # cord thickness of every O-ring

# --- End plate, layer by layer from the pump face outward ---------------------------------
T_THROAT = 3.0  # plain hole around the shaft
T_GLAND = 2.8  # shaft O-ring
T_FOL = 2.5  # seal follower
T_PLATE = 15.0
Z_BRG = T_THROAT + T_GLAND + T_FOL  # inner face of the bearing
SPACER_L = T_PLATE - (Z_BRG + BRG_W) + 1.5  # holds the collar 1.5 clear of the plate

# Groove for the 70x2 face O-ring: distance outside the bores (to its centreline), width, depth.
GROOVE_OFF, GROOVE_W, GROOVE_D = 4.2, 2.7, 1.55

# --- Fixings, as (x, y) -------------------------------------------------------------------
RODS = [(22, 26), (-22, 26), (22, -26), (-22, -26), (52, 0), (-52, 0)]
D_ROD = 5.5  # clearance hole for M5
DOWELS = [(38, -21), (-38, -21)]  # symmetric in x, so one plate design fits both ends

# --- Ports --------------------------------------------------------------------------------
PORT_R = 7.0
INSERT_X = 14.75  # squeezed between the port O-ring and the tie rod
Y_TOP = 33.0  # flat top of the body
HOSE_ID = 19.0

# --- Timing gears -------------------------------------------------------------------------
GZ = 20  # teeth
GM = 1.4  # module, in the transverse plane: GZ * GM = C
GBETA = 20.0  # herringbone helix angle
GPA = 20.0  # pressure angle
GW = 14.0  # face width
HUB_L, HUB_OD = 9.0, 24.0
GEAR_Z = 1.5 + COL_W + 0.5  # gear face, measured from the plate's outer face

# --- Covers: contents + 2 clearance + 3 end wall ------------------------------------------
GCOV_H = GEAR_Z + GW + HUB_L + 2 + 3
FCAP_H = 1.5 + COL_W + 2 + 3
