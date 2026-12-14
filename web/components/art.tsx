/** Original paper plane and books for the family dashboard. */
export function Illustration() {
  return (
    <svg className="art" viewBox="0 0 430 210" aria-hidden="true">
      <defs>
        <linearGradient id="plane" x2="1" y2="1">
          <stop stopColor="#fff" />
          <stop offset="1" stopColor="#d3e6ff" />
        </linearGradient>
        <linearGradient id="wing" x2=".8" y2="1">
          <stop stopColor="#a3c1ff" />
          <stop offset="1" stopColor="#6885fb" />
        </linearGradient>
        <linearGradient id="cover" x2=".2" y2="1">
          <stop stopColor="#ffc85a" />
          <stop offset="1" stopColor="#ff883c" />
        </linearGradient>
      </defs>
      <circle cx="290" cy="120" r="138" fill="#fff" opacity=".08" />
      <circle cx="290" cy="120" r="105" fill="#fff" opacity=".09" />
      <path
        fill="#c5c4ff"
        opacity=".32"
        d="M0 210q68-64 120-33t100-11q109-66 160-21l50 35v30"
      />
      <path
        d="M-5 178C62 175 154 142 117 115S88 179 202 96"
        fill="none"
        stroke="#e2e1ff"
        strokeWidth="2.5"
        strokeDasharray="6 8"
        strokeLinecap="round"
      />
      <path d="m140 53 161-29-91 101-13-47Z" fill="url(#plane)" />
      <path d="m197 78 104-54-87 66-4 35Z" fill="url(#wing)" />
      <path d="m210 125 26-30-22-5Z" fill="#4250c0" />
      <path d="m214 90 87-66-39 92Z" fill="white" />
      <g fill="none" stroke="#ffdc81" strokeWidth="3.3" strokeLinecap="round">
        <path d="M136 77l26-4m-10 17 23-7m-10 18 14-7" />
      </g>
      <g fill="#ffdb77">
        <path
          id="star"
          d="M350 35q1 12 12 13-11 2-12 14-2-12-13-14 11-1 13-13"
        />
        <use href="#star" transform="translate(-65 85) scale(.55)" />
        <use href="#star" transform="translate(-160 103) scale(.95)" />
      </g>
      <g fill="#fff">
        <circle cx="93" cy="52" r="3.5" />
        <circle cx="330" cy="84" r="3" />
        <circle cx="400" cy="70" r="3.5" />
        <circle cx="156" cy="141" r="2.5" />
      </g>
      <g transform="translate(219 172) rotate(-4)">
        <rect x="0" y="0" width="167" height="38" rx="12" fill="#383697" />
        <path d="M160 6H23q-13 0-13 12t13 13h137q-5-12 0-25" fill="#eeeaff" />
        <path d="M25 14h118M19 22h109" stroke="#c0b3ef" strokeWidth="2" />
        <path d="M48 14h16v32l-8-6-8 6Z" fill="#fb775a" />
      </g>
      <g transform="translate(240 144) rotate(-4)">
        <rect width="145" height="29" rx="9" fill="#158d99" />
        <path
          fill="#74e1d0"
          d="M10 0h134l-2 6H12q-13 8 0 18h130l2 5H10Q-8 14 10 0"
        />
        <path d="M139 6H12q-12 9 0 18h127Z" fill="#fafbff" />
        <path d="M24 15h110" stroke="#bdcee5" strokeWidth="2" />
      </g>
      <g transform="translate(258 118) rotate(-10)">
        <rect width="118" height="30" rx="9" fill="url(#cover)" />
        <rect x="13" width="5" height="30" fill="#ffecae" />
        <rect x="98" width="5" height="30" fill="#ffecae" />
        <rect x="42" y="11" width="35" height="7" rx="3" fill="#ffdf8a" />
      </g>
    </svg>
  );
}
