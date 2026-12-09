using UnityEngine;

[RequireComponent(typeof(Collider2D))]
public class PressureButton : MonoBehaviour
{
    public float holdSeconds = 0.35f;
    float _held;
    bool _latched;
    bool _notified;
    SpriteRenderer _renderer;

    void Awake()
    {
        _renderer = GetComponent<SpriteRenderer>();
    }

    void OnTriggerStay2D(Collider2D other)
    {
        if (other.GetComponent<PlayerMovement>() == null)
            return;
        _held += Time.deltaTime;
        if (_held >= holdSeconds && !_notified)
        {
            _notified = true;
            GameManager.Instance?.NotifyButtonHeld();
            _latched = GameManager.Instance != null && GameManager.Instance.Button1Pressed;
            if (_renderer != null)
                _renderer.color = _latched ? new Color(0.2f, 0.8f, 0.3f) : new Color(0.9f, 0.4f, 0.1f);
        }
    }

    void OnTriggerExit2D(Collider2D other)
    {
        if (other.GetComponent<PlayerMovement>() == null)
            return;
        _held = 0f;
        if (!_latched)
            _notified = false;
    }
}
