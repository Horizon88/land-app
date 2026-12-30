// Executed inside the offline Plot Swipe registry. Only numerical facts, vote
// identity and source tier accompany geometry. Never export listing text.
const inventory = require("./snowrecon_access_inventory.cjs");
function facts(row, values, terrain) {
  const v = row.review || values || row.batch || row;
  const number = (...xs) => xs.find(Number.isFinite) ?? null;
  const count = (xs) => (Array.isArray(xs) && xs.length) || null;
  return {
    tier: v.tier || row.tier || (row.rejected ? "rejected" : null),
    lots: number(
      v.lot_count,
      count(row.edge?.lots),
      count(row.members),
      count(v.parcel_shapes),
      count(v.parcels),
      count(v.ids),
      count(row.parcels),
      typeof v.parcel === "string" && v.parcel
        ? v.parcel.split("+").length
        : null,
    ),
    area: number(row.m2, v.m2, v.area_m2, v.ha * 10000),
    vertical: number(
      row.edge?.cut?.relief_m,
      v.vertical_m,
      v.drop,
      v.relief,
      v.relief_m,
      row.relief_m,
      terrain?.relief_m,
    ),
    back: number(
      v.return_15_25_m,
      v.return_m,
      v.median,
      terrain?.return_15_25_m,
    ),
    vote: row.u,
  };
}
inventory(false, facts).then((rows) =>
  process.stdout.write(JSON.stringify(rows)),
);
