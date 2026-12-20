import { memo } from "react";

export const Mark = () => (
  <svg width="35" height="35" viewBox="0 0 40 40">
    <path
      fill="currentColor"
      d="M3 34 17 5h6L9 34zm14-7 9-17 11 24h-7l-4.8-11-2 4z"
    />
  </svg>
);

function randomAt(n: number) {
  const x = Math.sin(n * 773.41) * 10734.83;
  return x - Math.floor(x);
}
const mountain = (i: number, x: number) =>
  [121, 142, 163, 182][i] +
  Math.sin((x + i * 71) / 70) * 18 +
  Math.sin((x - i * 29) / 21) * 4 +
  Math.sin(x / 6) * 1.5 +
  randomAt(x + i) * 2 -
  58 * Math.exp(-Math.pow((x - 558 + i * 6) / 106, 2));

export const Landscape = memo(function Landscape() {
  return (
    <svg
      className="landscape"
      viewBox="0 0 760 220"
      preserveAspectRatio="xMaxYMax slice"
      aria-hidden="true"
    >
      <defs>
        <linearGradient id="wash" x1="0" x2="1" y1="0" y2="0">
          <stop offset="0" stopColor="#f8f9f5" />
          <stop offset=".26" stopColor="#f8f9f5" stopOpacity=".96" />
          <stop offset=".68" stopColor="#f8f9f5" stopOpacity="0" />
        </linearGradient>
        <pattern
          id="engrave"
          patternUnits="userSpaceOnUse"
          width="4"
          height="4"
        >
          <path d="M0 4 4 0" stroke="#1b473b" strokeWidth=".55" opacity=".65" />
        </pattern>
        <pattern
          id="sunlines"
          patternUnits="userSpaceOnUse"
          width="2"
          height="3"
        >
          <path d="M0 0h2" stroke="#fffbeb" strokeWidth="1.25" />
        </pattern>
        <g id="tree">
          <path d="M0 0v-16" stroke="#24483e" strokeWidth="2" />
          <path
            d="M0-57Q-3-53-4-41L-6-24 -5-13 -2-7 3-8 6-16 5-33 3-47Z"
            fill="#284f42"
          />
          <path
            d="M0-51 -2-24 -1-12"
            stroke="#93ad94"
            fill="none"
            strokeWidth="1"
          />
        </g>
      </defs>
      <circle cx="598" cy="94" r="63" fill="#efbf7c" />
      <circle cx="598" cy="94" r="63" fill="url(#sunlines)" />
      {[0, 1, 2, 3].map((i) => {
        const d =
          "M0 220 " +
          Array.from(
            { length: 381 },
            (_, j) => "L" + j * 2 + " " + mountain(i, j * 2),
          ).join(" ") +
          " V220 Z";
        return (
          <g key={i}>
            <path
              d={d}
              fill={["#dbe4d9", "#c9d9cc", "#a1bba8", "#799f89"][i]}
            />
            <path d={d} fill="url(#engrave)" opacity={0.12 + i * 0.12} />
          </g>
        );
      })}
      <g fill="none" stroke="#536f61" strokeWidth="1.25">
        <path d="M410 57q6-1 10 5 1-7 8-8M448 38q6 0 8 4 3-5 8-5M469 64q5-1 8 3 2-4 7-5" />
      </g>
      <path
        d="M270 220C388 208 404 169 484 171S600 119 780 143V220Z"
        fill="#608575"
      />
      <path
        d="M280 220C388 208 404 169 484 171S600 119 780 143V220Z"
        fill="url(#engrave)"
      />
      <g
        transform="translate(550 66) skewY(-4)"
        fill="#f3edda"
        stroke="#496356"
        strokeWidth="1.25"
      >
        <path d="M-9 83H142V88H-9zM-5 79h142v4H-5zM-2 74h137v5H-2z" />
        <path d="M13 26H130V74H13Z" fill="#486456" />
        {Array.from({ length: 8 }, (_, j) => (
          <g key={j} transform={"translate(" + (j * 17 + 2) + " 0)"}>
            <path d="M1 30h8l1 43H0zM-1 26h12v4H-1zM-1 72h12v3H-1z" />
            <path d="M3 31v41m3-41v41" strokeWidth=".8" opacity=".55" />
          </g>
        ))}
        <path d="M-3 15H135V26H-3z" />
        <path d="M-8 16 67-8 141 16ZM4 13 67-4 126 13Z" fillRule="evenodd" />
        <path d="M-1 19h134M0 23h133" strokeWidth="1.7" strokeDasharray="3 5" />
      </g>
      {[
        [473, 180, 0.7],
        [493, 173, 1],
        [506, 169, 0.8],
        [534, 170, 1.42],
        [523, 171, 1.07],
        [670, 161, 0.75],
        [694, 161, 1.5],
        [712, 169, 2.1],
        [736, 159, 1.44],
        [756, 170, 1.87],
        [437, 202, 0.7],
      ].map(([x, y, s]) => (
        <use
          key={x}
          href="#tree"
          transform={"translate(" + x + " " + y + ") scale(" + s + ")"}
        />
      ))}
      <path d="M367 223Q483 194 544 158L686 142 760 150V220Z" fill="#365d50" />
      {Array.from({ length: 64 }, (_, i) => (
        <path
          key={i}
          d={
            "M" +
            (441 + 5.25 * i) +
            " 222q5 -27 " +
            (10 + randomAt(i) * 13) +
            " -" +
            (17 + i * 0.75 + randomAt(i) * 6)
          }
          stroke="#b3c2a2"
          fill="none"
          strokeWidth=".8"
          opacity=".34"
        />
      ))}
      <path d="M462 220Q562 195 644 171T768 159V220Z" fill="#234a3e" />
      <rect width="760" height="220" fill="url(#wash)" />
    </svg>
  );
});

export function Barrel() {
  return (
    <svg
      viewBox="0 0 145 93"
      width="123"
      role="img"
      aria-label="在木桶旁打盹的第欧根尼"
    >
      <g
        stroke="#675032"
        strokeWidth="1.7"
        strokeLinecap="round"
        strokeLinejoin="round"
      >
        <ellipse
          cx="70"
          cy="83"
          rx="66"
          ry="3.5"
          fill="#e1cf9f"
          stroke="none"
        />
        <g transform="translate(35,0) rotate(15,46,54)">
          <path
            d="M20 24Q55 17 84 26C96 31 97 70 84 76Q50 84 20 73Z"
            fill="#b7814c"
          />
          <path
            d="M22 30Q54 25 88 34M21 43Q66 39 92 46M21 55Q65 59 92 57M21 67Q58 75 90 68"
            fill="none"
          />
          <path
            d="M32 22Q47 47 32 77l6 1Q53 49 38 22ZM75 24Q89 50 75 78l6-1Q95 49 81 25Z"
            fill="#8d8265"
          />
          <ellipse cx="20" cy="49" rx="17" ry="25" fill="#e6b778" />
          <ellipse cx="20" cy="49" rx="13" ry="21" fill="#624833" />
        </g>
        <path d="M67 52q24-9 25 16l-3 11-43 1-16-9q-8-9 5-18z" fill="#e5c785" />
        <path d="M6 80q-3-5 3-6l25-5 15 1 4 10z" fill="#f6ddad" />
        <path
          d="M45 73Q25 57 42 46 58 45 68 55l13 21q-10 7-26 5z"
          fill="#f9f1d8"
        />
        <path d="M60 63q7 12 16 15M45 60q3 10 11 14" fill="none" />
        <path d="M41 51q-5-9 4-17 8-5 17 0 7 6 4 17L54 61z" fill="#ffd7a3" />
        <path
          d="M61 35q2-9 8-4 8-2 6 7 6 3 0 10 0 7-7 6l-5-7 4-5z"
          fill="#fff9e7"
        />
        <path
          d="M39 44q7 2 12 7l12-5q3 13-9 16-2 8-12 5-4 5-10-2-9-3-1-11 0-5 8-10"
          fill="#fff9e7"
        />
        <path
          d="M42 40q2 3 5 2m4 1q2 3 5 2m-11 0q-8 2-2 5m0 4 4 1M37 56q-4 2-3 4m15-3-3 4"
          fill="none"
        />
        <path d="M83 11h6l-6 7h6m7-15h9l-9 10h10M20 41h5l-5 6h5" fill="none" />
      </g>
    </svg>
  );
}
