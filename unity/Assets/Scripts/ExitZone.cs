using UnityEngine;

[RequireComponent(typeof(Collider2D))]
public class ExitZone : MonoBehaviour
{
    SpriteRenderer _renderer;

    void Awake()
    {
        _renderer = GetComponent<SpriteRenderer>();
    }

    void Update()
    {
        var game = GameManager.Instance;
        if (game == null || _renderer == null)
            return;
        _renderer.color = game.ExitUnlocked
            ? new Color(0.3f, 0.85f, 0.4f, 0.85f)
            : new Color(0.7f, 0.2f, 0.2f, 0.85f);
    }

    void OnTriggerStay2D(Collider2D other)
    {
        if (other.GetComponent<PlayerMovement>() == null)
            return;
        GameManager.Instance?.NotifyPlayerEnteredExit();
    }
}
