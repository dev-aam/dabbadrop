export default function SampleFoodSvg({ label = 'Fresh Cooked Meal' }) {
  return (
    <svg
      viewBox="0 0 240 120"
      className="w-full h-full object-cover"
      xmlns="http://www.w3.org/2000/svg"
    >
      <rect width="240" height="120" fill="#F2EDE4" />
      <circle cx="85" cy="60" r="38" fill="#FFFFFF" stroke="#1A1D1A" strokeWidth="2" />
      <circle cx="85" cy="60" r="28" fill="#E59A1A" opacity="0.88" />
      <circle cx="162" cy="60" r="32" fill="#FFFFFF" stroke="#1A1D1A" strokeWidth="2" />
      <circle cx="162" cy="60" r="24" fill="#1F6E43" opacity="0.25" />
      <text
        x="120"
        y="112"
        textAnchor="middle"
        fontFamily="Plus Jakarta Sans, sans-serif"
        fontSize="10"
        fontWeight="700"
        fill="#1A1D1A"
      >
        {label}
      </text>
    </svg>
  )
}
