
// =====================================================================
// GRAND HORIZON HOTEL MANAGEMENT SYSTEM
// PHASE 2 - ENTERPRISE ERP FRONTEND CONFIGURATION
// =====================================================================

// ---------------------------------------------------------------------
// 1. API GATEWAY CONFIGURATION
// ---------------------------------------------------------------------

const API_BASE_URL =
    "https://d33n7gpmd0.execute-api.ap-south-1.amazonaws.com/grandhorizonprod1";

const API_GATEWAY_URL = `${API_BASE_URL}/register`;

const PHASE2_APIS = {
    register: `${API_BASE_URL}/register`,
    pos: `${API_BASE_URL}/pos`,
    folio: `${API_BASE_URL}/folio`,
    housekeeping: `${API_BASE_URL}/housekeeping`,
    employees: `${API_BASE_URL}/employees`,
    inventory: `${API_BASE_URL}/inventory`
};

// S3 WEBSITE ORIGIN
const WEBSITE_ORIGIN =
    "http://eadillkhangrandhorizon.s3-website.ap-south-1.amazonaws.com";

// ---------------------------------------------------------------------
// 2. HOTEL ROOM CONFIGURATION
// 4 FLOORS - 5 ROOMS EACH - TOTAL 20 ROOMS
// ---------------------------------------------------------------------

const SEED_ROOMS = [

    // FLOOR 1
    { room: "101", type: "Standard Twin", rate: 4500, status: "Clean", guest: "-" },
    { room: "102", type: "Standard Twin", rate: 4500, status: "Clean", guest: "-" },
    { room: "103", type: "Deluxe King", rate: 6500, status: "Clean", guest: "-" },
    { room: "104", type: "Deluxe King", rate: 6500, status: "Clean", guest: "-" },
    { room: "105", type: "Deluxe King", rate: 6500, status: "Clean", guest: "-" },

    // FLOOR 2
    { room: "201", type: "Deluxe King", rate: 6500, status: "Clean", guest: "-" },
    { room: "202", type: "Executive Suite", rate: 11500, status: "Clean", guest: "-" },
    { room: "203", type: "Executive Suite", rate: 11500, status: "Clean", guest: "-" },
    { room: "204", type: "Executive Suite", rate: 11500, status: "Clean", guest: "-" },
    { room: "205", type: "Executive Family Suite", rate: 13500, status: "Clean", guest: "-" },

    // FLOOR 3
    { room: "301", type: "Executive Family Suite", rate: 13500, status: "Clean", guest: "-" },
    { room: "302", type: "Executive Family Suite", rate: 13500, status: "Clean", guest: "-" },
    { room: "303", type: "Grand Horizon Suite", rate: 16500, status: "Clean", guest: "-" },
    { room: "304", type: "Grand Horizon Suite", rate: 16500, status: "Clean", guest: "-" },
    { room: "305", type: "Grand Horizon Suite", rate: 16500, status: "Clean", guest: "-" },

    // FLOOR 4
    { room: "401", type: "Royal Horizon Penthouse", rate: 24000, status: "Clean", guest: "-" },
    { room: "402", type: "Royal Horizon Penthouse", rate: 24000, status: "Clean", guest: "-" },
    { room: "403", type: "Presidential Suite", rate: 32000, status: "Clean", guest: "-" },
    { room: "404", type: "Presidential Suite", rate: 32000, status: "Clean", guest: "-" },
    { room: "405", type: "Presidential Suite", rate: 32000, status: "Clean", guest: "-" }

];

// ---------------------------------------------------------------------
// 3. APPLICATION SESSION MANAGEMENT
// ---------------------------------------------------------------------

function isLoginPage() {
    return window.location.pathname.toLowerCase().endsWith("login.html");
}

function checkSession() {

    if (isLoginPage()) {
        return true;
    }

    const staff = localStorage.getItem("staff_session");
    const role = localStorage.getItem("staff_role");

    if (!staff || !role) {
        window.location.replace("login.html");
        return false;
    }

    return true;
}

function getStaffId() {

    return (
        localStorage.getItem("staff_session") ||
        sessionStorage.getItem("staff_session") ||
        null
    );
}

function getStaffRole() {
    return localStorage.getItem("staff_role") || null;
}

function getStaffName() {
    return localStorage.getItem("staff_name") || "Hotel Staff";
}

function logoutSession() {

    localStorage.removeItem("staff_session");
    localStorage.removeItem("staff_role");
    localStorage.removeItem("staff_name");

    sessionStorage.removeItem("staff_session");

    window.location.replace("login.html");
}

// ---------------------------------------------------------------------
// 4. SAFE LOCAL STORAGE FUNCTIONS
// ---------------------------------------------------------------------

function readLocalJSON(key, fallback = []) {

    try {
        const value = localStorage.getItem(key);

        return value ? JSON.parse(value) : fallback;

    } catch (error) {

        console.error("Local storage read error:", key, error);

        return fallback;
    }
}

function saveLocalJSON(key, value) {

    try {

        localStorage.setItem(key, JSON.stringify(value));

        return true;

    } catch (error) {

        console.error("Local storage save error:", key, error);

        return false;
    }
}

// ---------------------------------------------------------------------
// 5. GET LOCAL GUEST RECORDS
// ---------------------------------------------------------------------

function getCustomers() {

    const customers = readLocalJSON("hotel_guests", []);

    return Array.isArray(customers) ? customers : [];
}

// ---------------------------------------------------------------------
// 6. COMMON API REQUEST FUNCTION
// ---------------------------------------------------------------------

async function apiRequest(url, options = {}) {

    const response = await fetch(url, {
        ...options,
        credentials: "omit",
        headers: {
            "Accept": "application/json",
            ...(options.body ? {
                "Content-Type": "application/json"
            } : {}),
            ...(options.headers || {})
        }
    });

    const responseText = await response.text();

    let result = {};

    if (responseText) {

        try {
            result = JSON.parse(responseText);
        } catch {
            result = { message: responseText };
        }
    }

    if (!response.ok) {

        throw new Error(
            result.message ||
            result.error ||
            `API request failed: HTTP ${response.status}`
        );
    }

    return result;
}

// ---------------------------------------------------------------------
// 7. NORMALIZE API RESPONSE
// ---------------------------------------------------------------------

function normalizeArray(data) {

    if (Array.isArray(data)) {
        return data;
    }

    if (Array.isArray(data?.items)) {
        return data.items;
    }

    if (Array.isArray(data?.data)) {
        return data.data;
    }

    if (Array.isArray(data?.guests)) {
        return data.guests;
    }

    return [];
}

// ---------------------------------------------------------------------
// 8. CLOUD GUEST AND HOUSEKEEPING SYNCHRONIZATION
// ---------------------------------------------------------------------

async function fetchCustomersFromCloud() {

    try {

        const guestPromise = apiRequest(PHASE2_APIS.register, {
            method: "GET"
        });

        const housekeepingPromise = apiRequest(
            PHASE2_APIS.housekeeping,
            { method: "GET" }
        ).catch(error => {

            console.warn("Housekeeping API unavailable:", error);

            return null;
        });

        const [guestData, housekeepingData] = await Promise.all([
            guestPromise,
            housekeepingPromise
        ]);

        const cloudData = normalizeArray(guestData);

        let hkData = [];

        if (housekeepingData !== null) {

            hkData = normalizeArray(housekeepingData);

            saveLocalJSON("hotel_housekeeping_cloud", hkData);

        } else {

            hkData = readLocalJSON(
                "hotel_housekeeping_cloud",
                []
            );
        }

        // NORMALIZE GUEST RECORDS

        const guestsList = cloudData.map(item => {

            const derivedName =
                item.fullName ||
                (
                    item.firstName
                        ? `${item.firstName} ${item.lastName || ""}`.trim()
                        : ""
                ) ||
                item.name ||
                (
                    item.email
                        ? item.email.split("@")[0]
                        : "Registered Guest"
                );

            const status = String(item.status || "").toUpperCase();

            const normalizedStatus =
                status === "CHECKED_OUT" ||
                status === "CHECKED-OUT"
                    ? "Checked-Out"
                    : "Checked-In";

            return {

                name: derivedName,

                email: item.email || item.customerId || item.id || "",

                phone: item.phone || "-",

                room: String(
                    item.roomNumber || item.room || "Unassigned"
                ),

                roomNumber: String(
                    item.roomNumber || item.room || "Unassigned"
                ),

                roomType: item.roomType || "Standard Twin",

                checkIn:
                    item.checkIn ||
                    new Date().toISOString().split("T")[0],

                checkOut: item.checkOut || "-",

                actualCheckOut: item.actualCheckOut || "",

                idType: item.idType || "-",

                idNumber: item.idNumber || "-",

                idScanImage: item.idScanImage || "",

                depositAmount: item.depositAmount || "0.00",

                billingRef: item.billingRef || "-",

                status: normalizedStatus

            };

        });

        // PREPARE ROOM INFORMATION

        const rooms = JSON.parse(JSON.stringify(SEED_ROOMS));

        const activeByRoom = {};

        guestsList
            .filter(g => g.status === "Checked-In")
            .forEach(g => {

                if (g.roomNumber !== "Unassigned") {
                    activeByRoom[g.roomNumber] = g;
                }

            });

        const hkByRoom = {};

        hkData.forEach(h => {

            hkByRoom[String(h.roomNumber)] = h;

        });

        // UPDATE ROOM STATUS

        rooms.forEach(rm => {

            const occupiedGuest = activeByRoom[rm.room];

            const housekeeping = hkByRoom[rm.room];

            if (occupiedGuest) {

                rm.status = "Occupied";

                rm.guest =
                    `${occupiedGuest.name} (Out: ${occupiedGuest.checkOut || "—"})`;

            } else if (housekeeping) {

                const status = String(
                    housekeeping.status || ""
                ).toUpperCase();

                if (
                    status === "DIRTY" ||
                    status === "IN_PROGRESS"
                ) {

                    rm.status = "Dirty";

                    rm.guest =
                        housekeeping.notes || "Awaiting Housekeeping";

                } else if (status === "MAINTENANCE") {

                    rm.status = "Maintenance";

                    rm.guest =
                        housekeeping.notes || "Out of Order";

                } else if (status === "CLEAN") {

                    rm.status = "Clean";

                    rm.guest = "-";
                }

            }

        });

        // SAVE CLOUD DATA LOCALLY

        saveLocalJSON("hotel_guests", guestsList);

        saveLocalJSON("hotel_rooms", rooms);

        return true;

    } catch (error) {

        console.error(
            "Cloud synchronization failed:",
            error
        );

        console.warn(
            "Using existing local hotel data."
        );

        return false;
    }
}

// ---------------------------------------------------------------------
// 9. HOUSEKEEPING CLOUD UPDATE
// ---------------------------------------------------------------------

async function syncHousekeepingCloud(
    roomNumber,
    status,
    notes = ""
) {

    const staffId = getStaffId();

    if (!staffId) {
        throw new Error("Please login before updating housekeeping.");
    }

    try {

        const result = await apiRequest(
            PHASE2_APIS.housekeeping,
            {
                method: "PUT",

                body: JSON.stringify({

                    roomNumber: String(roomNumber),

                    status: status,

                    staffId: staffId,

                    notes: notes

                })
            }
        );

        return result;

    } catch (error) {

        console.error("Housekeeping update failed:", error);

        throw error;
    }
}

// ---------------------------------------------------------------------
// 10. AUTOMATIC CLOUD SYNCHRONIZATION
// ---------------------------------------------------------------------

function startAutoSync(
    renderCallback,
    intervalMs = 5000
) {

    let isRunning = false;

    let stopped = false;

    const sync = async () => {

        if (stopped || isRunning) {
            return;
        }

        isRunning = true;

        try {

            const updated = await fetchCustomersFromCloud();

            if (
                updated &&
                typeof renderCallback === "function"
            ) {

                renderCallback();
            }

        } catch (error) {

            console.error("Auto sync error:", error);

        } finally {

            isRunning = false;
        }
    };

    // INITIAL SYNCHRONIZATION

    sync();

    // REPEATED SYNCHRONIZATION

    const timer = setInterval(sync, intervalMs);

    // RETURN CLEANUP FUNCTION

    return function stopAutoSync() {

        stopped = true;

        clearInterval(timer);
    };
}

// ---------------------------------------------------------------------
// 11. APPLICATION INITIALIZATION
// ---------------------------------------------------------------------

function initializeHotelApplication() {

    if (!checkSession()) {
        return;
    }

    const staffInput = document.getElementById("dispStaffId");

    if (staffInput) {
        staffInput.value = getStaffId() || "";
    }

    const staffName = document.getElementById("dispStaffName");

    if (staffName) {
        staffName.textContent = getStaffName();
    }

    // Initialize room data if it does not exist

    if (!localStorage.getItem("hotel_rooms")) {

        saveLocalJSON(
            "hotel_rooms",
            JSON.parse(JSON.stringify(SEED_ROOMS))
        );
    }

}

// ---------------------------------------------------------------------
// 12. START APPLICATION
// ---------------------------------------------------------------------

if (document.readyState === "loading") {

    document.addEventListener(
        "DOMContentLoaded",
        initializeHotelApplication
    );

} else {

    initializeHotelApplication();

}

// =====================================================================
// END OF GRAND HORIZON HOTEL PHASE 2 FRONTEND CONFIGURATION
// =====================================================================
